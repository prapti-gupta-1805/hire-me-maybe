"""Account lifecycle rules shared by the API (requesting deletion) and worker (purging)."""

from datetime import timedelta

# DELETE /me only marks the account. The nightly purge job hard-deletes it this long
# afterwards, which leaves a window to cancel (POST /me/restore).
PURGE_AFTER = timedelta(days=7)
