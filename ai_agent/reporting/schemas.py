from __future__ import annotations

from pydantic import BaseModel


class ReportingInput(BaseModel):
    project_id: int | str
    export_pdf: bool = False
    output_dir: str | None = None
    report_template: str | None = None
