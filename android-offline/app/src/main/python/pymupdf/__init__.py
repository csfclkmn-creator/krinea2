"""Pure-Python pymupdf compatibility shim backed by pypdf for Android (Chaquopy)."""
from pypdf import PdfReader


class _Tools:
    @staticmethod
    def store_shrink(_percent: int = 100) -> None:
        pass


class _Page:
    def __init__(self, page):
        self._page = page

    def get_text(self) -> str:
        return self._page.extract_text() or ""


class _Doc:
    def __init__(self, path: str):
        self._reader = PdfReader(path)
        self.metadata = {
            "title": (self._reader.metadata.title if self._reader.metadata else "") or ""
        }

    def __len__(self):
        return len(self._reader.pages)

    def __iter__(self):
        for p in self._reader.pages:
            yield _Page(p)

    def __getitem__(self, idx):
        return _Page(self._reader.pages[idx])

    def close(self):
        pass


def open(path: str) -> _Doc:
    return _Doc(path)


TOOLS = _Tools()
