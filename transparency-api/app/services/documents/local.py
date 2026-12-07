"""Локальный экстрактор: регулярные выражения и разбор файлов без сети."""
import re
from io import BytesIO

from app.services.documents.extractor import DocumentExtractor

_INN = re.compile(r"\b(?:\d{10}|\d{12})\b")
_AMOUNT = re.compile(r"\b\d[\d\s]{2,}(?:[.,]\d{2})?\s*(?:руб(?:\.|лей)?|₽)\b", re.IGNORECASE)
_DATE = re.compile(r"\b(?:\d{2}\.\d{2}\.\d{4}|\d{4}-\d{2}-\d{2})\b")
_ORG = re.compile(
    r"\b(?:ООО|АО|ПАО|ФГУП|МУП|ГБУЗ|ГБУ|ГКУ)\s+[«\"]?"
    r"[^,\n;]{2,80}?(?=\s+(?:ИНН|КПП|ОГРН|контракт|договор|сумма|на)\b|[,;\n]|$)"
)
_CONTRACT = re.compile(
    r"(?:контракт|договор)[^\n]{0,40}?№\s*([A-Za-zА-Яа-я0-9][\wА-Яа-я./-]{0,30})",
    re.IGNORECASE,
)
_PERSON = re.compile(
    r"(?:ФИО|Руководитель|Директор|Главный бухгалтер)\s*[:\-]\s*"
    r"([А-ЯЁ][а-яё]+(?:\s+[А-ЯЁ][а-яё]+){1,2})"
)


class UnsupportedDocument(ValueError):
    """Формат не поддерживается локальным экстрактором."""


def extract_text(content: bytes, mime: str) -> str:
    """Текст документа: TXT, DOCX или PDF. Без OCR."""
    mime = (mime or "").lower()
    if mime.startswith("text/") or mime in {"application/json", ""}:
        try:
            return content.decode("utf-8-sig")
        except UnicodeDecodeError:
            return content.decode("cp1251", errors="ignore")
    if mime in {"application/vnd.openxmlformats-officedocument.wordprocessingml.document"}:
        return _docx_text(content)
    if mime == "application/pdf":
        return _pdf_text(content)
    raise UnsupportedDocument(f"формат {mime or 'неизвестен'} не поддерживается")


def _docx_text(content: bytes) -> str:
    try:
        from docx import Document
    except ImportError as exc:  # pragma: no cover — зависимость объявлена
        raise UnsupportedDocument("python-docx не установлен") from exc
    doc = Document(BytesIO(content))
    lines = [p.text for p in doc.paragraphs if p.text.strip()]
    for table in doc.tables:
        for row in table.rows:
            lines.extend(cell.text.strip() for cell in row.cells if cell.text.strip())
    return "\n".join(lines)


def _pdf_text(content: bytes) -> str:
    try:
        from pypdf import PdfReader
    except ImportError as exc:
        raise UnsupportedDocument(
            "PDF требует optional-зависимость pypdf; установите её или загрузите DOCX/TXT"
        ) from exc
    reader = PdfReader(BytesIO(content))
    return "\n".join(page.extract_text() or "" for page in reader.pages)


class LocalExtractor(DocumentExtractor):
    id = "local"
    title = "Локальные регулярные выражения"
    requires_network = False

    def available(self) -> tuple[bool, str]:
        return True, "Работает локально, без OCR и внешних сервисов"

    async def extract(self, content: bytes, mime: str) -> list[dict]:
        return extract_facts(extract_text(content, mime))


def extract_facts(text: str) -> list[dict]:
    """Факты из текста: организации, ИНН, ФИО, суммы, даты, номера контрактов."""
    facts: list[dict] = []
    seen: set[tuple[str, str]] = set()

    def add(kind: str, value: str) -> None:
        value = value.strip().strip(".,;:")
        if not value or (kind, value) in seen:
            return
        seen.add((kind, value))
        facts.append({"type": kind, "value": value, "source": "local"})

    for match in _INN.finditer(text):
        add("inn", match.group(0))
    for match in _AMOUNT.finditer(text):
        add("amount", match.group(0))
    for match in _DATE.finditer(text):
        add("date", match.group(0))
    for match in _ORG.finditer(text):
        add("organization", match.group(0))
    for match in _CONTRACT.finditer(text):
        add("contract_number", match.group(1))
    for match in _PERSON.finditer(text):
        add("person", match.group(1))
    return facts
