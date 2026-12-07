import pytest

from pakko.backends.base import Backend
from pakko.models import InstalledApp, Package, Source


def test_backend_cannot_be_instantiated_directly() -> None:
    with pytest.raises(TypeError):
        Backend()  # type: ignore[abstract]


def test_incomplete_backend_subclass_raises_type_error() -> None:
    class PartialBackend(Backend):
        @property
        def source(self) -> Source:
            return Source.DNF

    with pytest.raises(TypeError):
        PartialBackend()  # type: ignore[abstract]


def test_concrete_backend_contract_and_default_refresh_index() -> None:
    class DummyBackend(Backend):
        @property
        def source(self) -> Source:
            return Source.TARBALL

        def search(self, query: str) -> list[Package]:
            return []

        def install(self, package: Package, *, on_output=None) -> InstalledApp:
            return InstalledApp(
                name=package.name,
                source=self.source,
                source_id=package.source_id or package.name,
            )

        def remove(self, app: InstalledApp, *, on_output=None) -> None:
            return None

        def list_installed(self) -> list[InstalledApp]:
            return []

    backend = DummyBackend()
    assert backend.source is Source.TARBALL
    assert backend.refresh_index() == []
