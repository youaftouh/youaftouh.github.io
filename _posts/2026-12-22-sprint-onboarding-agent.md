---
layout: post
title: "Sprint Onboarding Agent"
categories: resources
tags: [forge, rovo, jira, confluence]
image: sprint-onboarding-agent.jpg
youtube_id: GWYE00a0UX0
---

I built Sprint Onboarding Agent for **Codegeist 2026** to help engineers joining a team mid-sprint or returning from leave. Ask the agent what's happening and it brings together the current Jira sprint and relevant Confluence pages in one conversation.

[Watch the walkthrough on YouTube](https://www.youtube.com/watch?v=GWYE00a0UX0) · [Read my Devpost submission](https://devpost.com/software/sprint-onboarding-agent) · [View the code on GitHub](https://github.com/youaftouh/sprint-onboarding-agent)

## Catching up on a sprint

In the demo, I ask Rovo to get me up to speed on a sprint called *MVP Login & Stability*. It starts with the team's goal and deadline. The team needs to ship the OAuth2 login flow and fix an Android crash before the December release.

From there, you can ask which issues are blocked, who owns them, or what work still needs an assignee. If a ticket needs more context, the agent can pull up its comments and linked documentation.

## How I built it

I used Atlassian Forge to give the Rovo agent four actions. Three work with Jira to find the active sprint, group issues by status, and inspect individual tickets. The fourth searches Confluence for relevant pages.

Each action calls the Atlassian APIs as the person asking the question, so their existing access permissions apply. I also packaged the sprint instructions as a reusable Rovo skill for other agents.
