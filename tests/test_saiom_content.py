"""SAIOM-approved Markdown pages are shown as guide pages."""
from app import saiom_content


def test_every_saiom_page_is_clean_and_complete():
    pages = saiom_content.load_pages()
    assert pages
    for path, page in pages.items():
        assert path.startswith("guides/")
        text = repr(page)
        assert "Rooman" not in text and "080 6945" not in text
        assert page["hero"]["h1"]["main"] and page["sections"]


def test_saiom_page_renders_with_faq_schema_and_sitemap(client):
    page = client.get("/guides/ai-development-company-dubai")
    assert page.status_code == 200
    assert b"FAQPage" in page.data
    assert b"/guides/ai-development-company-dubai" in client.get("/sitemap.xml").data
    assert b"/guides/ai-development-company-dubai" in client.get("/guides").data


def test_markdown_conversion(tmp_path):
    (tmp_path / "x.md").write_text(
        '---\ntitle: "T"\ndescription: "D"\nslug: "x"\ndate: "2026-01-01"\n'
        'faq: [{"question": "Q?", "answer": "A [l](/a)"}]\n---\n\n## Hero *word*\n\nIntro **bold**.\n\n'
        '[Go](/go)\n\n## Body\n\n- a\n- b\n\n### Sub\n\ntext\n\n## Frequently asked questions\n\n### Q?\n\nA\n',
        encoding="utf-8")
    page = saiom_content.load_pages(tmp_path)["guides/x"]
    assert page["hero"]["h1"]["main"] == "Hero word"
    assert [b["t"] for b in page["hero"]["blocks"]] == ["lede", "buttons"]
    assert [b["t"] for b in page["sections"][0]["blocks"]] == ["list", "h3", "p"]
    assert page["sections"][-1]["blocks"][0]["items"][0]["a"] == ['A <a href="/a">l</a>']


def test_additions_become_sections_and_a_faq_section(tmp_path):
    (tmp_path / "a.md").write_text(
        '---\ntitle: "T"\ndescription: "D"\nslug: "a"\npage: "/build/x"\ndate: "2026-01-01"\n'
        'faq: [{"question": "Q?", "answer": "A [l](/a)"}]\n---\n\n## First *one*\n\nIntro **bold**.\n\n'
        '## Second\n\n- a\n- b\n',
        encoding="utf-8")
    sections = saiom_content.load_additions(tmp_path)["build/x"]
    assert [s["title"] for s in sections] == ["First one", "Second", "Buyer questions"]
    assert len({s["id"] for s in sections}) == 3
    assert sections[-1]["blocks"][0]["t"] == "faq"
    assert saiom_content.load_additions(tmp_path / "missing") == {}


def test_every_addition_targets_a_real_page_and_is_clean():
    from app.routes import IMPORTED
    for path, sections in saiom_content.load_additions().items():
        assert path == "about" or path in IMPORTED, path
        assert sections
        assert "Rooman" not in repr(sections)


def test_additions_show_on_their_page_with_faq_schema(client):
    page = client.get("/build/custom-ai-builds/pricing")
    assert page.status_code == 200
    assert b"pay only for hosting and usage" in page.data.lower()
    assert b"Buyer questions" in page.data
    question = b"Is there a way to get a custom AI app built where I only pay for hosting and usage?"
    assert question in page.data
