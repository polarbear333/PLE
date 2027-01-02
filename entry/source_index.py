"""Exploratory source locators from observed text. No grader or deliverable input."""
from dataclasses import dataclass
import json
import re

# Deliberately conservative ASCII identifiers. No source equivalence or revision
# is assumed when retrieving a pointer, even between two identical codes.
DOC = re.compile(r"^\s*(?:document\s+|doc\s+)?"
                 r"([A-Z][A-Z0-9]{0,15}(?:-[A-Z0-9]{1,16}){1,5})(?=\s|[|:]|$)")
CLAUSE = re.compile(r"^\s*(?:(?:clause|section)\s+|§\s*)?"
                    r"((?:[a-z]\.)?\d{1,4}(?:\.\d{1,4}){1,4}[a-z]?)"
                    r"(?:[.):])?\s+(?=[A-Za-z])",re.I)
BREAK = re.compile(r"^\s*(?:={3,}|-{3,}|[^\s]+\.(?:pdf|docx)\b|\[\.\.\. \d+ characters cut)",re.I)
REVISION = re.compile(r"\b(?:rev(?:ision)?|issue|version)\.?\s*[:=]?\s*([\w.-]{1,32})",re.I)


@dataclass(frozen=True)
class Lead:
    document: str
    clause: str
    response: int
    header: int
    line: int
    end: int | None
    revision: str = "unknown"


def extract(responses):
    """Index positions only. Drop ambiguous sections on boundary changes."""
    leads = []
    for index,(_,text) in enumerate(responses):
        header = None
        pending = []
        for n,line in enumerate(text.splitlines(),1):
            doc = DOC.match(line)
            boundary = BREAK.match(line) or doc
            if boundary:
                end = n if header and doc and header[0]==doc[1] else None
                revision = "unknown"
                if header and end:
                    old,new = header[2],REVISION.search(line)
                    if old and new:
                        revision = "same label" if old[1]==new[1] else "conflict"
                for key,number in pending:
                    leads.append(Lead(header[0],key,index,header[1],number,end,revision))
                pending = []
                header = (doc[1],n,REVISION.search(line)) if doc and not BREAK.match(line) else None
            elif header:
                if match := CLAUSE.match(line):
                    pending.append((match[1],n))
        for key,number in pending:
            leads.append(Lead(header[0],key,index,header[1],number,None))
    return tuple(leads)


class SourceIndex:
    """Task-local hints only. A mention is never a requirement or a pass."""
    def __init__(self,mode):
        if mode not in ("preceding","paired"):
            raise ValueError("invalid index mode")
        self.mode = mode
        self.leads = {}
        self.reads = 0
        self.capped = False
        self.closed = False

    def observe(self,tool,text):
        if tool in ("write_file","edit_file"):
            self.closed = True
        if self.closed or tool not in ("read_file","bash"):
            return
        self.reads += 1
        if not isinstance(text,str) or len(text)>30000 or self.reads>256:
            self.capped = True
            return
        if tool=="bash" and not text.startswith("exit code 0\n"):
            return
        for item in extract(((self.reads,text),)):
            if self.mode=="paired" and not item.end:
                continue
            key = (item.document,item.clause)
            if key not in self.leads and len(self.leads)>=128:
                self.capped = True
                continue
            old = self.leads.get(key)
            flag = item.revision
            if old:
                # Never merge independent occurrences into one authoritative source.
                flag = "conflict" if "conflict" in (old[-1],flag) else "multiple"
            self.leads[key] = (self.reads,item.line,flag)

    def advice(self,saved):
        missing = [(*key,*link) for key,link in self.leads.items() if key not in saved]
        if not missing and not self.capped:
            return {}
        # Bound the marginal cost of extending the original check_register response.
        items = []
        extra = {"source_hints":dict(
            note="Unverified data only. Reopen original sources for scope and revision. "
                 "Do not add a clause solely on this hint. Fields are document, clause, "
                 "early read number, line and revision evidence.",
            unmatched=len(missing),index_capped=self.capped,examples=items)}
        for row in missing:
            items.append(row)
            if len(json.dumps(extra).encode())>1024:
                items.pop()
                break
        return extra


def encoded_size(leads):
    # Includes identifier dictionaries and offsets. Source bytes remain
    # necessary for resolving the pointers and are accounted for separately.
    docs, clauses, entries = {}, {}, []
    for item in leads:
        entries.append([docs.setdefault(item.document,len(docs)),
                        clauses.setdefault(item.clause,len(clauses)),
                        item.response,item.header,item.line,item.end])
    return len(json.dumps([list(docs),list(clauses),entries],separators=(",",":")).encode())
