/*!
 * NPEDATA — single source of truth for the Supabase REST endpoint and
 * public anon key, loaded by every page that talks to Supabase directly.
 *
 * Copyright 2026 Taoheed Abdulmanan Olaosebikan. All original code by the author.
 * Licensed under the Apache License, Version 2.0 — see LICENSE and NOTICE.
 *
 * Audit #10/#107: this key used to be copy-pasted into 19 HTML files plus
 * shared.js, each with its own hand-maintained literal -- rotating it meant
 * finding and editing 20 places by hand with no guarantee all of them were
 * caught. It's a public, read-only anon key (RLS-gated as of #1/#2), not a
 * secret in the confidentiality sense -- the actual risk #10 names is a
 * rotation silently missing a spot, not disclosure. One source now; load
 * this file before any script that reads NPE_SB_URL / NPE_SB_KEY.
 *
 * #107 follow-up: this is now the modern `sb_publishable_...` key, not the
 * original legacy `eyJhbGci...` JWT anon key that was exposed in ~299
 * commits. Supabase's dashboard had already provisioned this key
 * independently of the legacy one (confirmed live via the Supabase
 * management API), so switching to it is a same-permissions (RLS-gated
 * read-only), different-credential swap -- not a request to Supabase to
 * reissue the compromised one. The legacy key is disabled separately in the
 * Supabase dashboard once this is confirmed live, which this file alone
 * can't do.
 *
 * Per Supabase's own docs, a publishable/secret key is REJECTED if also
 * sent on `Authorization: Bearer` (only legacy JWT keys go there) -- every
 * fetch() call site that read this file was audited and changed to send
 * `apikey` only, with no `Authorization` header, as part of this same
 * change.
 *
 * main.py / export_seed.py intentionally still use the LEGACY key (via the
 * SUPABASE_KEY env var), not this one: the installed `supabase-py` 2.7.4
 * hard-validates its key against a JWT-shaped regex in Client.__init__ and
 * raises SupabaseException("Invalid API key") on sight of a `sb_...` key.
 * Moving the backend over needs a supabase-py upgrade first (its own
 * change, with its own compatibility testing) -- not bundled into a key
 * swap silently.
 */
var NPE_SB_URL = 'https://fjsytcmcxapfbrwvawmu.supabase.co/rest/v1';
var NPE_SB_KEY = 'sb_publishable_PBI-z7G_XGChz0QzZJyfOg_BlzIV2xZ';
