"""Super app SA3 — tìm kiếm chung (Ctrl + K) and entity pages (thẻ Host / VM): HTTP layer over
services/entities.py (input limits + auth); the logic and the caches live in the service."""
from fastapi import APIRouter, Depends, Path, Query
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import User
from ..security import get_current_user
from ..services import entities as svc

router = APIRouter(prefix="/api", tags=["entities"])


@router.get("/search", summary="Tìm nhanh host, VM, client backup, mã chi phí, nhà cung cấp")
def search(q: str = Query(min_length=2, max_length=80), full: str = Query(default="", pattern="^(host|vm)?$"), user: User = Depends(get_current_user), db: Session = Depends(get_db, scope="function")):
    """Hosts, VMs (name / IP / guest hostname), backup clients and — with a spend role — every
    business code (OPX / CPX / HD / BG / CTVP / TT) and vendors. At most 8 hits per type, except the type named
    by `full` (`more` = the total of a type that was cut)."""
    return svc.search(db, user, q, full)


@router.get("/entities/host", summary="Thẻ thông tin một host")
def host_card(name: str = Query(min_length=1, max_length=255), vcenter: str = Query(default="", max_length=64),
              user: User = Depends(get_current_user), db: Session = Depends(get_db, scope="function")):
    return svc.host_card(db, user, name, vcenter)


@router.get("/entities/vm", summary="Thẻ thông tin một VM")
def vm_card(name: str = Query(min_length=1, max_length=255), vcenter: str = Query(default="", max_length=64),
            user: User = Depends(get_current_user), db: Session = Depends(get_db, scope="function")):
    return svc.vm_card(db, user, name, vcenter)


@router.get("/entities/server/{serial}", summary="Thẻ máy chủ vật lý theo serial / service tag")
def server_card(serial: str = Path(min_length=1, max_length=128), user: User = Depends(get_current_user),
                db: Session = Depends(get_db, scope="function")):
    """Physical server (CI registry) by serial / service tag."""
    return svc.server_card(db, user, serial)


@router.get("/entities/datastore/{ci_id}", summary="Thẻ datastore: dung lượng, volume mảng, VM, tác động")
def datastore_card(ci_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db, scope="function")):
    """Datastore by CI id: capacity, array volume, VMs, impact."""
    return svc.datastore_card(db, user, ci_id)


@router.get("/entities/cluster", summary="Tìm CI của cluster theo tên và vCenter")
def cluster_ci(name: str = Query(min_length=1, max_length=255), vcenter: str = Query(default="", max_length=64),
               user: User = Depends(get_current_user), db: Session = Depends(get_db, scope="function")):
    """Cluster by name (+ vCenter) → CI id for the generic CI card."""
    return svc.cluster_ci(db, user, name, vcenter)
