from collections.abc import Iterable, Sequence
from itertools import batched

from sqlalchemy import ColumnElement, delete, func, insert, select
from sqlalchemy.orm import Session

from invoicematch.problems import NotFound, NoWorkspace
from invoicematch.store.tables import Owned, Workspace

ROWS_PER_INSERT = 500


class Scope:
    def __init__(self, session: Session, workspace: Workspace):
        self.session = session
        self.workspace = workspace

    def lock(self) -> None:
        wanted = select(Workspace).where(Workspace.id == self.workspace.id).with_for_update()
        workspace = self.session.scalars(wanted.execution_options(populate_existing=True)).one()
        if workspace.state != "active":
            raise NoWorkspace("This workspace was erased.")

    def query(self, model: type[Owned], *where: ColumnElement):
        return select(model).where(model.workspace_id == self.workspace.id, *where)

    def all(
        self, model: type[Owned], *where: ColumnElement, order_by: Sequence = (), limit: int | None = None
    ) -> list:
        wanted = self.query(model, *where).order_by(*(order_by or (model.id,))).limit(limit)
        return list(self.session.scalars(wanted))

    def first(self, model: type[Owned], *where: ColumnElement, order_by: Sequence = ()):
        found = self.all(model, *where, order_by=order_by, limit=1)
        return found[0] if found else None

    def one(self, model: type[Owned], row_id: int):
        found = self.first(model, model.id == row_id)
        if found is None:
            raise NotFound("Nothing was found with this number.")
        return found

    def count(self, model: type[Owned], *where: ColumnElement) -> int:
        return self.session.scalar(select(func.count()).select_from(self.query(model, *where).subquery()))

    def add(self, model: type[Owned], /, **values):
        row = model(workspace_id=self.workspace.id, **values)
        self.session.add(row)
        self.session.flush()
        return row

    def add_many(self, model: type[Owned], rows: Iterable[dict]) -> list[int]:
        ids: list[int] = []
        for batch in batched(rows, ROWS_PER_INSERT):
            owned = [{**row, "workspace_id": self.workspace.id} for row in batch]
            wanted = insert(model).returning(model.id, sort_by_parameter_order=True)
            ids += self.session.scalars(wanted, owned)
        return ids

    def remove(self, model: type[Owned], *where: ColumnElement) -> None:
        self.session.execute(delete(model).where(model.workspace_id == self.workspace.id, *where))
