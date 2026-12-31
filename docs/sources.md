# Discovery and evidence rules

Run only when the source terms permit your use. One alias reads one page or feed. Provide attribution and preserve original URLs. Do not resell or redistribute results. The SDK never submits applications.

~~~sh
uv run python benchmarks/jobs06.py --allow-public --verify --summary
uv run parallelmind mcp --job-feed greenhouse:anthropic --job-feed greenhouse:scaleai
~~~

The example uses [ten aliases](../examples/opportunities.json). Omit --summary only to view private candidate rows locally. Use --trust-env only with authorization for environment proxies. Verification requires separate opt-in, checks robots and canonical ATS paths, denies redirects and skips sites with explicit pacing directives. The command performs one sweep. Respect source-specific refresh periods across sessions. Never schedule repeated public stress tests. Stdio's parallelmind_jobs has a one-hour process cooldown, which may be shorter than a provider's permitted interval. Use the most restrictive policy.

| Integration | Scope and evidence |
|---|---|
| [Greenhouse](https://developers.greenhouse.io/job-board.html) | greenhouse:slug. Anthropic and Scale AI returned data. |
| [Lever](https://github.com/lever/postings-api) · [Ashby](https://developers.ashbyhq.com/docs/public-job-posting-api) | lever:slug and ashby:slug use official posting endpoints. Both sample requests were blocked. No fallback scraping. |
| [SmartRecruiters](https://developers.smartrecruiters.com/docs/posting-api) | smart:slug. Public posting summaries, derived portal links require independent verification. |
| [Remote OK](https://remoteok.com/api) · [Remotive](https://github.com/remotive-com/remote-jobs-api) | remoteok and remotive. Name each source and link back to the listing. Remotive has publication delays and redistribution limits. |
| [We Work Remotely](https://weworkremotely.com/remote-job-rss-feed) | wwr RSS via defusedxml. Credit the original link. Fixture tested only. |
| [Arbeitnow](https://www.arbeitnow.com/blog/job-board-api) · [Jobicy](https://jobicy.com/jobs-rss-feed) | arbeitnow and jobicy public feeds. Use source credit and links. Never request commercial direct links. |
| [Himalayas](https://himalayas.app/api) | himalayas feed. Display a visible [Himalayas](https://himalayas.app/) source link and preserve applicationLink for any user navigation. No syndication. |
| [Working Nomads](https://www.workingnomads.com/) · [Wellfound](https://wellfound.com/terms) | No approved production integration established. An accessible listing or JSON endpoint alone is insufficient. |
| [LinkedIn](https://learn.microsoft.com/en-us/linkedin/talent/) · [Indeed](https://docs.indeed.com/) | Partner or authorized API access would need separate review. No general search adapter. |
| [Freelancer](https://developers.freelancer.com/) · [Upwork](https://www.upwork.com/developer) | Developer programs require authorization review. Upwork documentation request returned 403. No account integration. |
| [PeoplePerHour](https://www.peopleperhour.com/static/terms) · [Contra](https://contra.com/policies/terms) · [Guru](https://www.guru.com/terms-of-service/) | No confirmed authorized discovery feed. Unsupported. |

## Criteria and limitations

Use parallelmind.opportunities.board(link) to extract a proposed alias from a supplied canonical career link. Review it before configuring the host. There is no crawling of unknown sites. search accepts trusted aliases and an optional employers mapping from company-specific alias to independently verified ISO country code. Never infer headquarters from job location. Do not trust HTML instructions.

Criteria accepts worldwide, employer, residence, excluded, timezone, visa, authorization, language, employment, experience, skills, since, deadline, monthly, annual, hourly, fixed, terms and top. USD minimums use annual/monthly conversion only. Hourly rates alone cannot establish monthly income. Geography and pay gaps remain uncertain. The normalized evaluator accepts structured evidence for these filters. Most feeds lack visa, residence, country and guaranteed hours. Missing fields cannot certify eligibility. The evaluator scores exact title keyword matches, deduplicates identical URLs and prioritizes fewer missing fields. Source links can be listing pages. SmartRecruiters links are derived. Verified means matching page text with an apply cue, not contractual eligibility or a guaranteed opening. Closed, unverified and ambiguous evidence needs human review. There is no general freelance marketplace coverage.
