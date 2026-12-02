# Browser test (Playwright) of the main user flows against a local server at http://127.0.0.1:8000.
# Needs a superuser admin@researchnest.test / Admin-pass-123 and imported data. Usage: python browser_e2e_test.py <screenshot-folder>
import sys
from playwright.sync_api import sync_playwright
out = sys.argv[1]
errors = []
with sync_playwright() as p:
    b = p.chromium.launch()
    page = b.new_page(viewport={'width': 1400, 'height': 900})
    page.on('console', lambda m: errors.append(m.text) if m.type == 'error' else None)
    page.on('pageerror', lambda e: errors.append(str(e)))
    page.goto('http://127.0.0.1:8000/')
    page.wait_for_selector('text=Welcome back')
    page.click('text=Create an account')
    page.fill('input[placeholder="Your name"]', 'Mina Park')
    page.fill('input[type=email]', 'mina3@student.test')
    page.fill('input[type=password]', 'Strong-pass-123')
    page.click('button:has-text("Create account")')
    page.wait_for_selector('text=Verify your email')
    code = page.locator('.verification-state b').inner_text()
    page.fill('input[aria-label="Verification code"]', code)
    page.click('text=Verify and continue')
    page.wait_for_selector('text=Recommended professors')
    page.screenshot(path=f'{out}/1-overview.png')
    # profile interests
    page.click('.side-nav >> text=Student profile')
    page.fill('textarea >> nth=0', 'Federated learning, Intrusion detection')
    page.click('button:has-text("Save profile")')
    page.wait_for_selector('text=Profile saved')
    # discover
    page.click('.side-nav >> text=Research discovery')
    page.wait_for_selector('.result-card')
    page.screenshot(path=f'{out}/2-discover.png')
    page.locator('.result-card .save-action').first.click()
    page.wait_for_selector('text=Saved to your shortlist')
    page.locator('.result-card .track-action').first.click()
    page.wait_for_selector('text=Application details')
    page.fill('input[aria-label="New task"]', 'Send CV')
    page.fill('input[aria-label="Task due date"]', '2026-12-04')
    page.click('button:has-text("Add task")')
    page.wait_for_selector('.task-row')
    page.screenshot(path=f'{out}/3-tracker.png')
    # detail with publications
    page.click('.side-nav >> text=Research discovery')
    page.locator('.result-card .result-name').first.click()
    page.click('.detail-tabs >> text=Publications')
    page.wait_for_selector('.publication-row')
    page.screenshot(path=f'{out}/4-detail.png')
    # seeking post
    page.click('.side-nav >> text=Explore feed')
    page.click('button:has-text("Create post")')
    page.select_option('.modal select', 'Seeking')
    page.fill('.modal input >> nth=0', 'Looking for a PhD lab in federated learning')
    page.fill('.modal textarea', 'MSc student with IDS research experience.')
    page.click('button:has-text("Publish post")')
    page.wait_for_selector('text=Post published')
    page.screenshot(path=f'{out}/5-feed.png')
    # sign out, admin
    page.wait_for_timeout(500)
    page.click('.top-profile'); page.click('.modal button:has-text("Sign out")')
    try:
        page.wait_for_selector('input[type=email]', timeout=8000)
    except Exception:
        page.screenshot(path=f'{out}/fail.png'); raise
    page.fill('input[type=email]', 'admin@researchnest.test'); page.fill('input[type=password]', 'Admin-pass-123')
    page.click('button:has-text("Sign in")')
    page.wait_for_selector('text=Recommended professors')
    page.click('.side-nav >> text=Moderation centre')
    page.click('.subtabs >> text=Users & roles')
    page.wait_for_selector('text=mina@student.test')
    page.screenshot(path=f'{out}/6-admin.png')
    page.click('.side-nav >> text=Data imports')
    page.wait_for_selector('.import-row')
    page.screenshot(path=f'{out}/7-imports.png')
    b.close()
print('console errors:', errors[:10])
