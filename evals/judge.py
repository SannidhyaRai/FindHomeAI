"""A second AI model that checks whether an answer is supported by its sources."""

from pydantic import BaseModel, Field

from agents.gemini import AgentError
from config.settings import BACKUP_MODEL, CHAT_MODEL
from evals.models import agent_model, limited

# Never the model that wrote the answers
JUDGE_MODEL = CHAT_MODEL if agent_model() == BACKUP_MODEL else BACKUP_MODEL

_PROMPT = """Check whether an answer is supported by its sources. Use only the sources, not what you know.

An answer is supported only if every claim in it is stated in the sources or follows directly from them. Saying that something is not covered is not a claim. Different wording is fine. Added advice, conditions or facts that the sources don't contain are not supported.
{notes}
QUESTION: {question}

SOURCES:
{sources}

ANSWER:
{answer}"""


class Claim(BaseModel):
    claim: str = Field(description="One claim from the answer.")
    closest_source_text: str = Field(description="The words in the sources closest to the claim.")
    supported: bool = Field(description="Whether those words support the claim.")


class Verdict(BaseModel):
    """The result of checking every claim in an answer."""

    claims: list[Claim]


def get_judge():
    model = limited(JUDGE_MODEL)
    model.timeout, model.max_retries = 90, 3
    return model.with_structured_output(Verdict)


def find_unsupported(judge, question: str, sources: str, answer: str, notes: str = "") -> list[str]:
    prompt = _PROMPT.format(question=question, sources=sources, answer=answer, notes=notes)
    verdict = judge.invoke(prompt)
    if verdict is None:
        raise AgentError("The judge gave no verdict")
    return [item.claim for item in verdict.claims if not item.supported]
