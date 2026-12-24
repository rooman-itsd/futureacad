"""Build / Transform / Staffing / GCC / Careers pages rendered from
app/content/imported.json."""
import pytest
from markupsafe import escape

from app import routes
from app.routes import IMPORTED

PATHS = sorted(IMPORTED)


@pytest.mark.parametrize("path", PATHS)
def test_imported_page_renders_its_content(client, path):
    page = IMPORTED[path]
    body = client.get(f"/{path}").get_data(as_text=True)
    assert str(escape(page["hero"]["h1"]["main"])) in body
    for section in page["sections"]:
        if section.get("title"):
            assert str(escape(section["title"])) in body


@pytest.mark.parametrize("path,section", [
    ("build/products", "build"), ("transform/managed-ai", "transform"),
    ("transform/ai-bos", "transform"),
    ("staffing-gcc/domestic", "staffing"), ("gcc-services", "gcc"),
])
def test_imported_page_highlights_its_nav_dropdown(client, path, section):
    ids = {"build": "navBuild", "transform": "navTransform", "staffing": "navStaffing",
           "gcc": "navGcc"}
    body = client.get(f"/{path}").get_data(as_text=True)
    drop = body.split(f'id="{ids[section]}"', 1)[1]
    assert 'nav__drop-btn is-active' in drop.split("</button>", 1)[0]


# Pages kept out of the menu: section indexes, sub-pages and case studies are
# reached from the pages that link to them; Omnis and BlueLinked are
# deliberately unlisted; the legal pages and Careers sit in the footer.
OFF_MENU = {
    "transform", "build/omnis", "build/bluelinked",
    "build", "build/custom-ai-builds/pricing", "build/custom-ai-builds/examples",
    "build/startup-varsity/founders-track", "build/startup-varsity/partners",
    "build/how-to-choose", "transform/managed-ai-functions", "transform/outcome-based-ai",
    "careers", "privacy", "terms", "build/apply-founder", "build/apply-intern",
}
OFF_MENU |= {p for p in PATHS if p.startswith("transform/case-study/")}
# Guides sit in the footer and on the /guides page, not in the menu.
OFF_MENU |= {p for p in PATHS if p == "guides" or p.startswith("guides/")}
UNLINKED = {"build/omnis", "build/bluelinked", "careers"}


def test_nav_links_to_the_local_pages(client):
    body = client.get("/").get_data(as_text=True)
    for path in PATHS:
        if path not in OFF_MENU:
            assert f'href="/{path}"' in body, path


@pytest.mark.parametrize("url", ["/", "/about", "/services", "/work", "/build/products"])
def test_footer_links_the_legal_pages_but_not_careers(client, url):
    page, footer = client.get(url).get_data(as_text=True).split('<footer class="fa-footer">', 1)
    assert 'href="/careers"' not in footer, url
    for path in ("privacy", "terms"):
        assert f'href="/{path}"' in footer, (url, path)
        # Footer only: the menu tabs stay as they are.
        assert f'href="/{path}"' not in page, (url, path)


def test_off_menu_pages_are_linked_from_another_imported_page(client):
    bodies = {p: client.get(f"/{p}").get_data(as_text=True) for p in PATHS}
    for path in OFF_MENU - UNLINKED:
        assert any(f'href="/{path}"' in b for p, b in bodies.items() if p != path), path


def test_imported_links_stay_off_the_old_cloudfront_origin(client):
    for path in PATHS:
        assert "cloudfront.net" not in client.get(f"/{path}").get_data(as_text=True), path


def test_forms_post_through_the_contact_api(client):
    body = client.get("/build/apply-intern").get_data(as_text=True)
    assert "data-imported-form" in body
    assert 'data-csrf="' in body
    assert "js/imported.js" in body


def test_content_is_reread_when_the_file_changes(client, monkeypatch):
    changed = dict(IMPORTED)
    changed["gcc-services"] = {**IMPORTED["gcc-services"],
                               "hero": {**IMPORTED["gcc-services"]["hero"],
                                        "h1": {"main": "Freshly imported", "accent": ""}}}
    # Registered first so monkeypatch restores the real content afterwards.
    monkeypatch.setattr(routes, "IMPORTED", IMPORTED)
    monkeypatch.setattr(routes, "_imported_mtime", -1)
    real_loads = routes.json.loads
    # Only the imported content changes; seo.json and page_faq.json read as usual.
    monkeypatch.setattr(routes.json, "loads",
                        lambda text: changed if '"gcc-services"' in text and '"_note"' not in text
                        else real_loads(text))
    assert "Freshly imported" in client.get("/gcc-services").get_data(as_text=True)


def test_readiness_score_renders_every_question_and_the_report_fields(client):
    quiz = routes._assessment("readiness-score")
    body = client.get("/transform/ai-readiness-score").get_data(as_text=True)
    assert "BackNext" not in body
    assert body.count("data-rs-step>") == len(quiz["questions"]) + 1  # plus team size
    for q in quiz["questions"]:
        assert str(escape(q["q"])) in body
    # The result's report form posts like the other forms, with the score attached.
    form = body.split('id="rs-lead"', 1)[1]
    assert "data-imported-form" in form
    for name in ("rs-score", "rs-plan", "rs-areas", "rs-answers"):
        assert f'type="hidden" name="{name}"' in form


def test_saiom_keywords_set_the_title_and_description(client):
    """SEO titles from app/content/seo.json win over the imported ones."""
    html = client.get("/build/product/ai-tutor").get_data(as_text=True)
    assert "<title>AI Tutor: Study AI &amp; Homework Helper — FutureAcad</title>" in html
    assert "AI homework helper" in html
    assert 'property="og:title" content="AI Tutor: Study AI &amp; Homework Helper — FutureAcad"' in html


def test_seo_overrides_only_name_real_pages():
    import json
    from pathlib import Path
    content = Path(__file__).parent.parent / "app" / "content"
    pages = json.loads((content / "imported.json").read_text(encoding="utf-8"))
    seo = json.loads((content / "seo.json").read_text(encoding="utf-8"))
    for path, meta in seo.items():
        if path.startswith("_"):
            continue
        assert path in pages, path
        assert len(meta.get("title", "")) <= 47, path
        assert len(meta.get("description", "")) <= 160, path


def test_sitemap_lists_every_public_page(client):
    r = client.get("/sitemap.xml")
    assert r.status_code == 200 and r.mimetype == "application/xml"
    xml = r.get_data(as_text=True)
    for path in ("/", "/contact", "/build/product/ai-tutor", "/transform/ai-bos"):
        assert f"<loc>https://futureacad.ae{path}</loc>" in xml
    assert "/build/omnis<" not in xml and "/build/bluelinked<" not in xml


def test_pages_carry_canonical_and_organization_schema(client):
    html = client.get("/build/hireai").get_data(as_text=True)
    assert '<link rel="canonical" href="https://futureacad.ae/build/hireai" />' in html
    assert '"@type": "Organization"' in html


def test_faq_blocks_become_faqpage_schema(client):
    html = client.get("/build/custom-ai-builds").get_data(as_text=True)
    assert '"@type": "FAQPage"' in html and "Is it really free?" in html


def test_thin_pages_get_their_good_to_know_faq(client):
    """Pages SAIOM flagged as thin carry the extra FAQ from page_faq.json."""
    for path, question in (("/build/apply-intern", "Is the internship paid?"),
                           ("/partner/hiring", "What does it cost to hire?"),
                           ("/work", "Are these real products?")):
        html = client.get(path).get_data(as_text=True)
        assert 'id="good-to-know"' in html and question in html, path
        assert '"@type": "FAQPage"' in html, path


def test_saiom_drafts_add_sections_to_gcc_and_edu_erp(client):
    gcc = client.get("/gcc-services").get_data(as_text=True)
    assert 'id="in-house-vs-pods"' in gcc and "How to size up a GCC-as-a-Service provider." in gcc
    erp = client.get("/build/product/edu-erp").get_data(as_text=True)
    assert 'id="accreditation-reporting"' in erp and "NAAC and AICTE report formats" in erp
    assert erp.index('id="accreditation-reporting"') < erp.index('id="good-to-know"')


def test_home_page_keeps_the_search_console_verification_tag(client):
    html = client.get("/").get_data(as_text=True)
    assert '<meta name="google-site-verification" content="aG5QbpqsvsFyLIs1V3-86h1elsVh_cqBWEvf0iP2Sic" />' in html


def test_keyword_faqs_use_the_searches_people_make(client):
    """Questions phrased as genuine searches (Google autocomplete) sit on the matching page."""
    for path, question in (("/build/custom-ai-builds", "How much does AI app development cost in Dubai"),
                           ("/staffing-gcc", "Can I hire AI engineers in Dubai"),
                           ("/build/product/crm-voice-agent", "Can an AI calling agent handle sales calls?")):
        assert question in client.get(path).get_data(as_text=True), path


def test_gcc_page_targets_micro_gcc(client):
    html = client.get("/gcc-services").get_data(as_text=True)
    assert "<title>Micro GCC Setup in India: GCC-as-a-Service — FutureAcad</title>" in html
    assert "What is a micro GCC" in html


def test_low_difficulty_keywords_are_on_their_pages(client):
    assert "What is the build operate transfer model?" in client.get("/gcc-services").get_data(as_text=True)
    staffing = client.get("/staffing-gcc").get_data(as_text=True)
    assert "<title>IT Staffing Company in UAE and India — FutureAcad</title>" in staffing
    assert "staffing companies in the UAE" in staffing
    voice = client.get("/build/product/crm-voice-agent").get_data(as_text=True)
    assert "<title>AI Voice Agent India: Conversational AI Calling — FutureAcad</title>" in voice


def test_home_links_the_futureacad_linkedin_page(client):
    html = client.get("/").get_data(as_text=True)
    assert 'href="https://www.linkedin.com/company/futureacaduae/"' in html
    assert '"sameAs": ["https://www.linkedin.com/company/futureacaduae/"' in html
    assert 'aria-label="FutureAcad on Instagram"' in html
    assert 'aria-label="FutureAcad on Facebook"' in html


def test_hireai_links_go_to_hiresolution(client):
    for path in ("/", "/services", "/about", "/build/hireai", "/build/products"):
        html = client.get(path).get_data(as_text=True)
        assert "hireai.rooman.com" not in html, path
    assert client.get("/hireai").headers["Location"] == "https://hiresolution.ai/"


def test_no_page_shows_rooman_branding_or_its_phone_numbers(client):
    """Copied Rooman branding on futureacad.ae got the site flagged as deceptive by Google."""
    import re
    xml = client.get("/sitemap.xml").get_data(as_text=True)
    paths = [u.replace("https://futureacad.ae", "") or "/" for u in re.findall(r"<loc>([^<]+)</loc>", xml)]
    paths += ["/build/omnis", "/build/bluelinked"]
    for path in paths:
        html = client.get(path).get_data(as_text=True)
        # the one phone number FutureAcad itself publishes in the footer
        visible = html.replace("tel:+919071079878", "").replace("+91 90710 79878", "")
        # product links that must redirect to the live apps (CRM and AI Tutor); any other Rooman text still fails
        for allowed in ("https://crm.rooman.net", "crm.rooman.net", "https://lms.rooman.com", "lms.rooman.com",
                        "https://erp.rooman.net", "erp.rooman.net",
                            "https://marketing.rooman.net", "marketing.rooman.net"):
            visible = visible.replace(allowed, "")
        for bad in ("Rooman", "ROOMAN", "rooman.com", "rooman.net", "tel:", "wa.me/", "6945 1000", "97390"):
            assert bad not in visible, (path, bad)


def test_admin_login_is_kept_out_of_search(client):
    r = client.get("/admin/login")
    assert r.headers.get("X-Robots-Tag") == "noindex, nofollow"


def test_admin_lives_at_an_unlisted_address():
    """No public /admin password page, and robots.txt does not advertise one."""
    from pathlib import Path

    from config import Config
    assert Config.ADMIN_URL_PREFIX != "/admin"
    robots = (Path(__file__).parent.parent / "app" / "static" / "robots.txt").read_text(encoding="utf-8")
    assert "admin" not in robots.lower()


def test_footer_shows_the_phone_number(client):
    html = client.get("/").get_data(as_text=True)
    assert 'href="tel:+919071079878"' in html
    assert "+91 90710 79878" in html


def test_guides_are_listed_linked_and_in_the_sitemap(client):
    index = client.get("/guides").get_data(as_text=True)
    assert "/guides/cost-to-build-an-ai-app" in index
    guide = client.get("/guides/cost-to-build-an-ai-app").get_data(as_text=True)
    assert "What does an AI app cost to build?" in guide
    assert '"@type": "FAQPage"' in guide
    assert "Rooman" not in guide and "Rooman" not in index
    assert 'href="/guides"' in client.get("/").get_data(as_text=True)
    sitemap = client.get("/sitemap.xml").get_data(as_text=True)
    assert "/guides/cost-to-build-an-ai-app" in sitemap




def test_home_page_says_it_is_a_dubai_company(client):
    html = client.get("/").get_data(as_text=True)
    assert "<title>FutureAcad — Dubai AI Startup" in html
    assert "a Dubai-based deep tech startup" in html
    assert '"alternateName": ["FutureAcad Dubai"' in html
    assert '"foundingLocation"' in html
    assert "Rooman" not in html


def test_geo_pages_have_breadcrumbs_dates_and_llms_txt(client):
    guide = client.get("/guides/cost-to-build-an-ai-app").get_data(as_text=True)
    assert '"@type": "BreadcrumbList"' in guide and '"@type": "Article"' in guide
    assert '"dateModified": "2026-11-24"' in guide
    assert '"@type": "WebPage"' in client.get("/gcc-services").get_data(as_text=True)
    assert "<lastmod>2026-11-24</lastmod>" in client.get("/sitemap.xml").get_data(as_text=True)
    llms = client.get("/llms.txt")
    assert llms.mimetype == "text/plain" and "Dubai-based deep tech startup" in llms.get_data(as_text=True)
    assert "Rooman" not in llms.get_data(as_text=True)
