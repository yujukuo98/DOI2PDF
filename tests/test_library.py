from doi2pdf.library import LibraryStore, vancouver_authors, vancouver_citation


def test_vancouver_authors_uses_last_name_and_initials_without_periods():
    creators = [
        {"creatorType": "author", "firstName": "Jane A.", "lastName": "Smith"},
        {"creatorType": "author", "firstName": "Wei", "lastName": "Chen"},
        {"creatorType": "editor", "firstName": "Ignored", "lastName": "Editor"},
    ]
    assert vancouver_authors(creators) == "Smith JA, Chen W"


def test_vancouver_authors_truncates_to_six_then_et_al():
    creators = [{"creatorType": "author", "firstName": f"F{i}", "lastName": f"Author{i}"} for i in range(8)]
    result = vancouver_authors(creators)
    assert result.endswith(", et al")
    assert result.count(",") == 6  # six names joined + trailing ", et al"


def test_vancouver_authors_falls_back_to_organization_name():
    creators = [{"creatorType": "author", "name": "World Health Organization"}]
    assert vancouver_authors(creators) == "World Health Organization"


def test_vancouver_citation_matches_icmje_journal_article_pattern():
    entry = {
        "creators": [{"creatorType": "author", "firstName": "Scott D.", "lastName": "Halpern"},
                     {"creatorType": "author", "firstName": "Peter A.", "lastName": "Ubel"}],
        "title": "Solid-organ transplantation in HIV-infected patients",
        "publicationTitle": "N Engl J Med",
        "date": "2002-07-25",
        "volume": "347",
        "issue": "4",
        "pages": "284-7",
        "DOI": "10.1056/NEJMra020632",
    }
    citation = vancouver_citation(entry)
    assert citation == (
        "Halpern SD, Ubel PA. Solid-organ transplantation in HIV-infected patients. "
        "N Engl J Med. 2002;347(4):284-7. doi:10.1056/NEJMra020632"
    )


def test_vancouver_citation_degrades_gracefully_with_sparse_metadata():
    assert vancouver_citation({"title": "Untitled preprint", "DOI": "10.1/x"}) == "Untitled preprint. doi:10.1/x"
    assert vancouver_citation({}) == "Untitled reference."


def test_library_store_round_trips_and_dedupes_by_path(tmp_path):
    pdf = tmp_path / "paper.pdf"
    pdf.write_bytes(b"%PDF-1.4\n")
    store = LibraryStore(tmp_path / "library.json")
    metadata = {"title": "A study", "creators": [{"creatorType": "author", "firstName": "A", "lastName": "One"}],
                "date": "2024", "publicationTitle": "Journal X", "DOI": "10.1/abc"}
    store.add(path=pdf, doi="10.1/abc", metadata=metadata)
    store.add(path=pdf, doi="10.1/abc", metadata=metadata)  # re-adding (e.g. re-fetch) must not duplicate
    entries = store.list()
    assert len(entries) == 1
    assert entries[0]["filename"] == "paper.pdf"
    assert entries[0]["creators"] == [{"creatorType": "author", "firstName": "A", "lastName": "One"}]


def test_library_store_remove_and_corrupt_file_fails_closed(tmp_path):
    path = tmp_path / "library.json"
    store = LibraryStore(path)
    pdf = tmp_path / "paper.pdf"
    pdf.write_bytes(b"%PDF-1.4\n")
    entry = store.add(path=pdf, doi="10.1/abc", metadata={"title": "A study"})
    assert store.remove(entry["path"]) == 1
    assert store.list() == []

    path.write_text("not json", encoding="utf-8")
    assert LibraryStore(path).list() == []


def test_library_store_drops_non_bibliographic_creator_fields(tmp_path):
    store = LibraryStore(tmp_path / "library.json")
    pdf = tmp_path / "paper.pdf"
    pdf.write_bytes(b"%PDF-1.4\n")
    entry = store.add(
        path=pdf, doi="10.1/abc",
        metadata={"creators": [{"creatorType": "author", "lastName": "One", "someInternalField": "secret"}]},
    )
    assert entry["creators"] == [{"creatorType": "author", "lastName": "One"}]
