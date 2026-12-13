"""One bounded research agent; no independent model verifier."""
from .field_research import FieldResearch

MAX_ITERATIONS = 28
MAX_SECONDS = 300
EVIDENCE_TIMEOUT = 30

class Agent:
    def __init__(self, llm, web, callback=None, *, max_iterations=MAX_ITERATIONS,
                 max_seconds=MAX_SECONDS, evidence_timeout=EVIDENCE_TIMEOUT):
        self.llm, self.web, self.callback = llm, web, callback
        self.max_iterations = max(1, min(int(max_iterations), 40))
        self.evidence_timeout = max(5, min(float(evidence_timeout), 90))
        self.max_seconds = max(1, min(float(max_seconds), 600))

    def run(self, program, mode='live'):
        return FieldResearch(self.llm, self.web, self.callback,
                             self.max_iterations, self.max_seconds, self.evidence_timeout).run(program, mode)
