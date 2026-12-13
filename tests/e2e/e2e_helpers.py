"""Shared browser steps for the E2E suite (login, import wizard, analysis run)."""

from __future__ import annotations

import urllib.parse
from pathlib import Path


SURVEY_ANSWERS = (("role", "PhD student"), ("sector", "University / academia"), ("material", "Polymers / plastics"))


class CallbackTracker:
    """Track Dash callbacks only; the Dash worker can outlive a page load."""

    def __init__(self, page) -> None:
        self.page = page
        self.issued = 0
        self.in_flight: set = set()
        self.http_errors: list[str] = []
        page.on("request", self._on_request)
        page.on("requestfinished", self._on_done)
        page.on("requestfailed", self._on_failed)
        page.on("response", self._on_response)

    @staticmethod
    def _is_callback(request) -> bool:
        return "_dash-update-component" in request.url

    def _on_request(self, request) -> None:
        if self._is_callback(request):
            self.issued += 1
            self.in_flight.add(request)

    def _on_done(self, request) -> None:
        self.in_flight.discard(request)

    def _on_failed(self, request) -> None:
        self.in_flight.discard(request)
        # Dash itself aborts superseded requests; only real failures count.
        if self._is_callback(request) and "ERR_ABORTED" not in str(request.failure):
            self.http_errors.append(f"failed {request.failure}: {request.post_data_json.get('output')}")

    def _on_response(self, response) -> None:
        if response.status >= 500:
            self.http_errors.append(f"{response.status} {response.url.split('?')[0]}")

    def wait_idle(self, quiet_ms: int = 1500, timeout_ms: int = 45000) -> None:
        """Block until nothing is in flight and nothing new starts for ``quiet_ms``."""
        waited = 0
        seen = -1
        while waited < timeout_ms:
            if not self.in_flight and self.issued == seen:
                return
            seen = self.issued
            self.page.wait_for_timeout(quiet_ms)
            waited += quiet_ms
        raise AssertionError(
            f"Dash callbacks never went idle ({self.issued} issued, {len(self.in_flight)} in flight)"
        )


def answer_survey_modal(page, answers=SURVEY_ANSWERS) -> None:
    """Pick one option per survey dropdown, submit, and close the welcome tour."""
    for field, label in answers:
        page.click(f"#onboarding-{field}")
        page.click(f"[role='option']:has-text('{label}')")
    page.click("#onboarding-submit")
    page.wait_for_function(
        "document.getElementById('onboarding-status')?.textContent === 'done'", timeout=10000
    )
    # Answering turns the modal into the three-step welcome; leave it.
    page.click(".onboarding-modal.show #onboarding-welcome-later", timeout=10000)
    page.wait_for_selector(".onboarding-modal.show", state="detached", timeout=10000)


def login(
    page, base_url: str, *, user: str = "user", return_to: str = "/app/", answer_survey: bool = True
) -> None:
    """Drive the real OAuth flow end-to-end via the mock provider.

    ``/auth/login`` → provider authorize URL (mock → straight back to
    ``/auth/callback``) → session cookie set → redirect to ``return_to``.

    First sign-in opens the blocking profile survey; unless
    ``answer_survey`` is False it is answered through the modal so other
    tests see the app. Pages that are not Dash app pages are left alone.
    """
    target = (
        f"{base_url}/auth/login?return_to={urllib.parse.quote(return_to, safe='')}"
        f"&login_hint={urllib.parse.quote(user)}"
    )
    page.goto(target, wait_until="commit")
    page.wait_for_url(
        f"{base_url}{return_to}*", timeout=20000, wait_until="commit"
    )
    if answer_survey and return_to.startswith("/app"):
        page.wait_for_function(
            "['required', 'done'].includes(document.getElementById('onboarding-status')?.textContent)",
            timeout=20000,
        )
        if page.text_content("#onboarding-status") == "required":
            answer_survey_modal(page)


def import_via_wizard(page, file_path: Path, *, modality: str = "DSC") -> None:
    """Import one file through the six-step wizard on the home page.

    Expects the page to be on ``/app/`` after login. Returns once the dataset
    row (file stem) appears in the loaded-datasets table.
    """
    page.wait_for_selector("#wizard-step-1", timeout=20000)
    page.click(f"[id*='modality-select']:has-text('{modality}')")
    page.wait_for_selector("#wizard-step-2:not([style*='none'])", timeout=15000)
    page.set_input_files("#file-upload input[type='file']", str(file_path))
    # The preview builds asynchronously after upload. Wait for the preview of
    # *this* file: after an earlier import the old preview table is still
    # attached and would let the wizard confirm the previous file again.
    page.wait_for_function(
        """name => {
            const el = document.getElementById('mapping-preview-status');
            return el && el.textContent.includes('Preview ready: ' + name);
        }""",
        arg=file_path.name,
        timeout=20000,
    )
    page.wait_for_selector("#step2-next-btn:not([disabled])", timeout=15000)
    page.click("#step2-next-btn")
    page.wait_for_selector("#wizard-step-3:not([style*='none'])", timeout=15000)
    page.click("#step3-next-btn")
    page.wait_for_selector("#wizard-step-4:not([style*='none'])", timeout=15000)
    page.click("#step4-next-btn")
    page.wait_for_selector("#wizard-step-5:not([style*='none'])", timeout=15000)
    page.click("#step5-next-btn")
    page.wait_for_selector("#wizard-step-6:not([style*='none'])", timeout=15000)
    page.click("#import-mapped-btn")
    page.wait_for_selector(f"#datasets-table >> text={file_path.stem}", timeout=20000)


def run_analysis(page, base_url: str, page_slug: str) -> None:
    """Open ``/app/<page_slug>`` and run the default workflow template.

    ``page_slug`` is the page route and the component-id prefix (``dsc``,
    ``tga``, ``dta``, ``ftir``, ``raman``, ``xrd``).
    """
    page.goto(f"{base_url}/app/{page_slug}", wait_until="domcontentloaded")
    # The run button lives in the inactive "Run" tab.
    page.click(f"#{page_slug}-left-tabs .nav-link:has-text('Run')")
    page.wait_for_selector(f"#{page_slug}-run-btn:not([disabled])", timeout=25000)
    page.click(f"#{page_slug}-run-btn")
    page.wait_for_selector(
        f"#{page_slug}-run-status .alert-success, #{page_slug}-run-status [class*='success']",
        timeout=60000,
    )
