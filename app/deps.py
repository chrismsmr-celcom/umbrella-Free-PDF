"""État partagé et helpers communs aux routers (sessions de scan, file batch, réponses fichiers)."""
import tempfile
import os
import uuid
import shutil
import mimetypes
import time
import asyncio
from typing import List
from fastapi import APIRouter, Form, HTTPException
from fastapi import FastAPI, UploadFile, File, HTTPException, Form, BackgroundTasks, Request
from fastapi.responses import FileResponse, StreamingResponse, HTMLResponse, JSONResponse  # AJOUTÉ JSONResponse
from utils.core import cleanup, create_zip_on_disk
from utils.images import images_to_pdf, pdf_to_images
from utils.watermark import apply_watermark
from dataclasses import dataclass
from enum import Enum
from typing import Dict, Any, List as ListType
from app.validation import secure_filename, safe_name  # noqa: F401  (ré-exportés)

start_time = time.time()

# Sessions de scan mobile : {session_id: {"path": str|None, "timestamp": float}}
scan_sessions = {}
STORAGE_DIR = os.path.join(tempfile.gettempdir(), "umbrella_scans")
os.makedirs(STORAGE_DIR, exist_ok=True)
SCAN_EXPIRATION_TIME = 15 * 60


@dataclass
class SavedUpload:
    """Fichier déjà enregistré sur disque, utilisable par le worker après la fin de la requête."""
    filename: str
    path: str


class TaskStatus(Enum):
    PENDING = "pending"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"


@dataclass
class BatchTask:
    task_id: str
    status: TaskStatus
    total_files: int
    processed_files: int
    current_file: str
    results: ListType[str]
    errors: ListType[str]
    created_at: float
    updated_at: float
    temp_dir: str


class BatchQueueProcessor:
    """Processeur batch avec file d'attente pour éviter les crashes RAM"""
    
    def __init__(self):
        self.tasks: Dict[str, BatchTask] = {}
        self.queue = asyncio.Queue()
        self.worker_running = False
        
    async def start_worker(self):
        """Démarre le worker en arrière-plan"""
        if self.worker_running:
            return
        self.worker_running = True
        asyncio.create_task(self._worker_loop())
        print("✅ Batch queue worker démarré")
    
    async def _worker_loop(self):
        """Boucle principale du worker - traite un fichier à la fois"""
        while self.worker_running:
            try:
                task_info = await self.queue.get()
                task_id = task_info["task_id"]
                files = task_info["files"]
                temp_dir = task_info["temp_dir"]
                
                await self._process_task(task_id, files, temp_dir)
                self.queue.task_done()
                
            except asyncio.CancelledError:
                break
            except Exception as e:
                print(f"❌ Erreur worker: {e}")
                await asyncio.sleep(1)
    
    async def _process_task(self, task_id: str, files: List[UploadFile], temp_dir: str):
        """Traite une tâche fichier par fichier (séquentiel)"""
        task = self.tasks.get(task_id)
        if not task:
            return
        
        all_results = []
        
        for idx, file in enumerate(files):
            # Mise à jour du statut
            task.status = TaskStatus.PROCESSING
            task.current_file = file.filename
            task.processed_files = idx
            task.updated_at = time.time()
            
            try:
                # Sauvegarder le fichier temporairement
                # Le fichier a déjà été écrit sur disque par la route (un UploadFile
                # est fermé par Starlette dès que la requête HTTP se termine).
                file_path = file.path
                
                # Convertir ce PDF en images
                print(f"📄 Traitement [{idx+1}/{len(files)}]: {file.filename}")
                result = await asyncio.to_thread(pdf_to_images, file_path, temp_dir)
                
                if result:
                    all_results.extend(result)
                
                # Nettoyer le fichier PDF temporaire
                if os.path.exists(file_path):
                    os.remove(file_path)
                
                # Forcer le garbage collector
                import gc
                gc.collect()
                
                # Pause pour libérer la RAM
                await asyncio.sleep(0.5)
                
            except Exception as e:
                error_msg = f"Erreur {file.filename}: {str(e)}"
                task.errors.append(error_msg)
                print(f"❌ {error_msg}")
            
            # Réinitialiser le pointeur du fichier pour le prochain
            await file.seek(0)
        
        # Finalisation
        task.results = all_results
        task.status = TaskStatus.COMPLETED if all_results else TaskStatus.FAILED
        task.updated_at = time.time()
        
        print(f"🎉 Batch {task_id} terminé: {len(all_results)} images générées")
    
    async def add_batch(self, task_id: str, files: List[UploadFile], temp_dir: str) -> str:
        """Ajoute un batch à la queue"""
        
        task = BatchTask(
            task_id=task_id,
            status=TaskStatus.PENDING,
            total_files=len(files),
            processed_files=0,
            current_file="",
            results=[],
            errors=[],
            created_at=time.time(),
            updated_at=time.time(),
            temp_dir=temp_dir
        )
        
        self.tasks[task_id] = task
        
        await self.queue.put({
            "task_id": task_id,
            "files": files,
            "temp_dir": temp_dir
        })
        
        return task_id
    
    def get_status(self, task_id: str) -> Dict:
        """Récupère le statut d'une tâche"""
        task = self.tasks.get(task_id)
        if not task:
            return {"error": "Task not found"}
        
        return {
            "task_id": task.task_id,
            "status": task.status.value,
            "total_files": task.total_files,
            "processed_files": task.processed_files,
            "current_file": task.current_file,
            "progress": int((task.processed_files / task.total_files) * 100) if task.total_files > 0 else 0,
            "errors": task.errors,
            "completed": task.status == TaskStatus.COMPLETED,
            "failed": task.status == TaskStatus.FAILED,
            "results_count": len(task.results)
        }
    
    def get_results(self, task_id: str) -> ListType[str]:
        """Récupère les résultats d'une tâche"""
        task = self.tasks.get(task_id)
        return task.results if task else []
    
    def cleanup_task(self, task_id: str):
        """Nettoie une tâche terminée"""
        if task_id in self.tasks:
            task = self.tasks[task_id]
            if os.path.exists(task.temp_dir):
                shutil.rmtree(task.temp_dir, ignore_errors=True)
            del self.tasks[task_id]


batch_processor = BatchQueueProcessor()


def handle_batch_response(processed_files, background_tasks, temp_dir):
    """Gère le renvoi d'un fichier unique ou d'un ZIP de manière sécurisée."""
    
    if not processed_files:
        background_tasks.add_task(cleanup, temp_dir)
        raise HTTPException(status_code=500, detail="Aucun fichier n'a pu être traité.")

    # 1. Application du filigrane
    for f_path in processed_files:
        if f_path.lower().endswith(".pdf"):
            try:
                apply_watermark(f_path)
            except Exception as e:
                print(f"⚠️ Warning Watermark: {e}")

    # 2. Préparation de la réponse
    try:
        # CAS 1 : Plusieurs fichiers -> On crée un ZIP PHYSIQUE sur le disque
        if len(processed_files) > 1:
            zip_filename = f"umbrella_pack_{uuid.uuid4().hex[:5]}.zip"
            zip_path = os.path.join(temp_dir, zip_filename)
            
            # Utilise une fonction qui écrit le ZIP sur le disque (plus stable que StreamingResponse)
            create_zip_on_disk(processed_files, zip_path)
            
            # On utilise FileResponse avec le background task intégré
            return FileResponse(
                zip_path,
                media_type="application/zip",
                filename=zip_filename,
                background=background_tasks.add_task(cleanup, temp_dir)
            )

        # CAS 2 : Un seul fichier
        else:
            file_to_send = processed_files[0]
            if not os.path.exists(file_to_send):
                raise FileNotFoundError
                
            filename = os.path.basename(file_to_send)
            mime_type, _ = mimetypes.guess_type(file_to_send)
            
            return FileResponse(
                file_to_send,
                media_type=mime_type or "application/octet-stream",
                filename=filename,
                background=background_tasks.add_task(cleanup, temp_dir)
            )

    except Exception as e:
        background_tasks.add_task(cleanup, temp_dir)
        print(f"❌ Erreur lors de la réponse: {e}")
        raise HTTPException(status_code=500, detail="Erreur interne lors de la génération du téléchargement.")


def cleanup_expired_scans():
    """
    Garbage Collector optimisé pour Makem Group / 360PDF.
    Nettoie les sessions et fichiers de plus de 15 minutes.
    """
    now = time.time()
    expired_ids = []

    # 1. Identification des sessions périmées
    # On travaille sur une copie des clés pour être 100% safe
    for sid in list(scan_sessions.keys()):
        data = scan_sessions[sid]
        if (now - data.get("timestamp", 0)) > SCAN_EXPIRATION_TIME:
            file_path = data.get("path")
            
            # Suppression physique du fichier
            if file_path and os.path.exists(file_path):
                try:
                    if os.path.isfile(file_path):
                        os.remove(file_path)
                        print(f"🗑️ Fichier supprimé : {os.path.basename(file_path)}")
                except Exception as e:
                    print(f"⚠️ Erreur suppression fichier {sid}: {e}")
            
            expired_ids.append(sid)

    # 2. Nettoyage de la mémoire vive
    for sid in expired_ids:
        scan_sessions.pop(sid, None)

    if expired_ids:
        print(f"🧹 Umbrella GC : {len(expired_ids)} sessions nettoyées. Statut : OK.")

