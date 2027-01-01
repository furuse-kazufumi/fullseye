"""統合した旧名の頁は案内だけなので、中身は統合先の頁で確かめる。 / The page of a merged name only points to the page it was merged into."""
from fullseye._name_upgrades import canonical, source_name


def page_of(name: str) -> str:
    """*name* の説明を持つ頁の名前(統合していない op は同じ名前)。 / Name of the page that holds the help of *name*."""
    return source_name(canonical(name))
