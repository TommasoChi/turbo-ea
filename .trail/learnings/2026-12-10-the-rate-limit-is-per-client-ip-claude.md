---
title: The rate limit is per client IP, so a low limit on a route called at every edit hits a whole office
author: Claude
date: 2026-12-10
branch: feat/survey-cost-items-licenses
id: l-2b9d5f17
scope: repo
status: active
src: agent
touches:
  - backend/app/core/rate_limit.py
  - backend/app/api/v1/surveys.py
---

## Decided
The survey preview routes and the survey submit are limited to 60 requests a minute. The VAPT of 10 Dec 2026 found that a replay of 200 operations holds the card row lock for about 1.5 seconds, so a caller at 120 a minute could keep the card's writers waiting most of the time. The owner chose 60.

## Tried and ruled out
- 30 a minute: `rate_limit_key` is the socket peer, or the `X-Real-IP` address when the proxy header is trusted. It is never the user. Respondents behind one NAT share the limit, and the survey page calls the preview at every edit in the Costs or Licensing section, so a few colleagues answering together would get 429.
- 120 a minute, as before the VAPT: leaves the lock finding as it was.

## Watch out
- The test suite turns the limiter off (`conftest.py`). `test_surveys_submit_rate_limit.py` checks the registered limit through slowapi's private `_route_limits`; it does not exercise a 429.
- A limit per user would need a different key function. Nobody asked for it.
