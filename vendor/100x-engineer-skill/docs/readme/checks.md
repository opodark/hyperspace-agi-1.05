# Security audits

The Security badge says passed only when both Trust Hub and Socket pass the skill. It turns red when Trust Hub fails the skill, and amber when either one warns or is still pending. Socket gives the badge only a count of alerts, so any Socket alert shows as amber and a Socket failure can only be seen on its own page. A dash means a result could not be read.

| Report | What it covers |
| --- | --- |
| [Gen Agent Trust Hub](https://www.skills.sh/deadinternetstudios/100x-engineer-skill/100x/security/agent-trust-hub) | Skill audit |
| [Socket Security](https://www.skills.sh/deadinternetstudios/100x-engineer-skill/100x/security/socket) | Skill audit |

## Other reports

These reports do not affect the Security badge.

| Report | What it covers |
| --- | --- |
| [GitHub Actions](https://github.com/DeadInternetStudios/100x-engineer-skill/actions/workflows/ci.yml) | Tests on the main branch |
| [SonarCloud](https://sonarcloud.io/summary/new_code?id=DeadInternetStudios_100x-engineer-skill) | Code quality gate |
| [OpenSSF Best Practices](https://www.bestpractices.dev/projects/17870) | Project practices |

The [OpenSSF Scorecard](https://scorecard.dev/viewer/?uri=github.com/DeadInternetStudios/100x-engineer-skill) is a separate rating. The [CodeRabbit review count](https://coderabbit.ai) measures activity. Neither affects the number of checks that passed.

[Back to the README](../../README.md)
