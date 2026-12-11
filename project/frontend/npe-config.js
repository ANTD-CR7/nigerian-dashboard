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
 */
var NPE_SB_URL = 'https://fjsytcmcxapfbrwvawmu.supabase.co/rest/v1';
var NPE_SB_KEY = 'eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJpc3MiOiJzdXBhYmFzZSIsInJlZiI6ImZqc3l0Y21jeGFwZmJyd3Zhd211Iiwicm9sZSI6ImFub24iLCJpYXQiOjE3NzU4OTcxOTgsImV4cCI6MjA5MTQ3MzE5OH0.0lGkBdBsY7bQGu4jlHQA0MKm54dd51QwJTdeill_ADw';
