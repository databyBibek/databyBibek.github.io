import unittest
from dataclasses import replace

from publication_rehearsal import ReleaseRejected, rehearse
from release_validation.gate import Claim, Evidence, ReleaseApproval, ReleaseCandidate, digest_candidate


def approved(body="A queue holds pending jobs.", path="/blog/queues/"):
    candidate = ReleaseCandidate(
        "candidate", "Queue basics", body, path,
        (Claim(body, ("evidence",)),),
        (Evidence("evidence", body, "https://example.org/queues", True, True),),
    )
    return candidate, ReleaseApproval(digest_candidate(candidate), "synthetic-reviewer", True)


class PublicationTests(unittest.TestCase):
    def test_retry_revision_and_restore(self):
        first, approval = approved()
        initial = rehearse((), "article", first, approval, expected_revision=None)
        self.assertIs(rehearse(initial, "article", first, approval, expected_revision=None), initial)
        next_candidate, next_approval = approved("A queue can be bounded.")
        updated = rehearse(initial, "article", next_candidate, next_approval,
                           expected_revision=initial[-1].revision_id)
        restored = rehearse(updated, "article", first, approval,
                            expected_revision=updated[-1].revision_id,
                            restore_revision=initial[-1].revision_id)
        self.assertEqual(restored[:-1], updated)
        self.assertEqual(restored[-1].body, initial[-1].body)
        self.assertEqual(restored[-1].canonical_path, initial[-1].canonical_path)
        self.assertNotEqual(restored[-1].revision_id, initial[-1].revision_id)
        self.assertFalse(hasattr(restored[-1], "evidence"))

    def test_tampered_approval_and_collision(self):
        candidate, approval = approved()
        initial = rehearse((), "article", candidate, approval, expected_revision=None)
        with self.assertRaisesRegex(ReleaseRejected, "canonical_path_already_reserved"):
            rehearse(initial, "different", candidate, approval, expected_revision=None)
        with self.assertRaisesRegex(ReleaseRejected, "release_validation_failed"):
            rehearse((), "article", replace(candidate, title="Changed"), approval, expected_revision=None)

    def test_url_change_stale_revision_and_invalid_restore(self):
        candidate, approval = approved()
        initial = rehearse((), "article", candidate, approval, expected_revision=None)
        moved, moved_approval = approved(path="/blog/new/")
        with self.assertRaisesRegex(ReleaseRejected, "cannot_change_canonical_path"):
            rehearse(initial, "article", moved, moved_approval, expected_revision=initial[-1].revision_id)
        edited, edited_approval = approved("A queue has a length.")
        with self.assertRaisesRegex(ReleaseRejected, "stale_revision"):
            rehearse(initial, "article", edited, edited_approval, expected_revision="stale")
        with self.assertRaisesRegex(ReleaseRejected, "restore_content_mismatch"):
            rehearse(initial, "article", edited, edited_approval,
                     expected_revision=initial[-1].revision_id, restore_revision=initial[-1].revision_id)
