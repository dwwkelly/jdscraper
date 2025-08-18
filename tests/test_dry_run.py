from jdscraper.dry_run import run_dry_run


def test_resume_and_reseed_dry_run():
    # This will raise AssertionError if behavior is wrong
    run_dry_run()

