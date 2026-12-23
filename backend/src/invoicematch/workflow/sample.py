import tomllib
from pathlib import Path

from invoicematch.engine.models import Rules
from invoicematch.ingest.files import FileLimits
from invoicematch.ingest.headers import HeaderBook
from invoicematch.ingest.mapping import Mapping
from invoicematch.ingest.suggest import Columns, suggest_by_rules, suggest_date_format, suggest_number_format
from invoicematch.problems import Conflict
from invoicematch.store.audit import PERSON, SYSTEM, entry, record
from invoicematch.store.scope import Scope
from invoicematch.store.tables import MatchRun, Upload
from invoicematch.workflow.runs import check_invoices
from invoicematch.workflow.uploads import add_upload, approve_mapping, stored_sheet


def load_sample(
    scope: Scope, folder: Path, book: HeaderBook, states: dict[str, str], rules: Rules, limits: FileLimits
) -> MatchRun:
    scope.lock()
    if scope.count(Upload, Upload.status != "removed"):
        raise Conflict("Sample data can only be loaded into an empty workspace.")
    record(
        scope, [entry(PERSON, "sample_loaded", "workspace", "Simulated files with columns set in advance")]
    )
    files = tomllib.loads((folder / "sample.toml").read_text(encoding="utf-8"))["file"]
    for file in files:
        content = (folder / file["name"]).read_bytes()
        upload = add_upload(
            scope, file["kind"], file["source_name"], file["name"], content, limits, len(files), SYSTEM
        )
        mapping = known_mapping(file["kind"], Columns(stored_sheet(scope, upload), states), book)
        approve_mapping(scope, upload.id, mapping, states, rules, SYSTEM)
    return check_invoices(scope, rules)


def known_mapping(kind: str, columns: Columns, book: HeaderBook) -> Mapping:
    choices = suggest_by_rules(kind, columns, book)
    field_of = {choice.column: name for name, choice in choices.items() if choice.column}
    return Mapping(
        {header: field_of.get(header) for header in columns.headers},
        suggest_date_format(kind, choices, columns).name,
        suggest_number_format(kind, choices, columns).name,
    )
