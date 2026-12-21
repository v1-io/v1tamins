# Triage Labels

These are the canonical triage roles and the label strings this repository uses
on GitHub Issues.

| Role | Label in this repo | Exists today |
| --- | --- | --- |
| Needs triage | `needs-triage` | yes |
| Needs information | `needs-info` | yes |
| Ready for agent | `ready-for-agent` | yes |
| Ready for human | `ready-for-human` | yes |
| Won't fix | `wontfix` | yes |

All five triage labels exist in the repository today.

Create any future labels deliberately, through the GitHub UI or
`gh label create`, rather than letting an agent create them as a side effect of
triaging one issue. Label vocabulary on a public repository is visible to
everyone who reads it, so it should be a decision rather than an accident.

The repository also carries GitHub's stock labels — `bug`, `documentation`,
`duplicate`, `enhancement`, `good first issue`, `help wanted`, `invalid`,
`question`. Those describe what an issue is about. The five above describe what
should happen to it next. Keep the two sets separate; do not overload `question`
to mean `needs-info`.
