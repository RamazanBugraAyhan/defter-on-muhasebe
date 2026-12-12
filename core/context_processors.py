"""Her şablona otomatik eklenen değişkenler."""
from pathlib import Path

from django.conf import settings


def company(request):
    """Aktif şirket ve kullanıcının rolü (menüde neyin görüneceğine karar verir)."""
    m = getattr(request, "membership", None)
    return {
        "company": getattr(request, "company", None),
        "membership": m,
        "can_edit": bool(m and m.can_edit),
        "is_owner": bool(m and m.is_owner),
    }


_asset_version = None


def asset_version(request):
    """CSS/JS değişince tarayıcı eski önbelleği kullanmasın diye dosya adına eklenen sürüm (?v=...).

    Geliştirmede her istekte yeniden bakılır; canlıda bir kez hesaplanır.
    """
    global _asset_version
    if settings.DEBUG or _asset_version is None:
        root = Path(settings.BASE_DIR) / "static"
        times = [p.stat().st_mtime for p in root.rglob("*") if p.suffix in (".css", ".js")]
        _asset_version = str(int(max(times, default=0)))
    return {"V": _asset_version}
