"""Shared browser steps for the E2E suite (login, import wizard, analysis run)."""

from __future__ import annotations

from pathlib import Path


def login(page, base_url: str, *, user: str = "user", return_to: str = "/app/") -> None:
    """Open the dashboard at ``return_to``; AxisBench is local-only, no sign-in.

    ``user`` is kept so call sites stay readable; every visitor is the local user.
    """
    page.goto(f"{base_url}{return_to}", wait_until="commit")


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
