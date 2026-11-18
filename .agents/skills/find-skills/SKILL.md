---
name: find-skills
description: Find relevant agent skills, inspect their source and dependencies, and integrate requested additions as reviewed changes. Use when looking for an existing skill or extending the curated personal library.
---

# Find and integrate skills

1. Identify the requested capability and check the current catalog first.
2. Search official repositories, source documentation or `npx skills find QUERY`.
   Verify relevance, maintenance, license, required tools and permissions by
   reading the actual skill. Popularity alone does not establish quality.
3. Present a small set of relevant candidates with source links and trade-offs.
   A request to search is not authorization to install. If installation was
   already requested, continue within that authorization without asking again.
4. Fetch an authorized candidate into a disposable project outside tracked
   dotfiles. Use project scope, a specific skill and explicit agent selection;
   inspect `npx skills add --help` for the installed CLI before using its flags.
   A project-scoped copy can be obtained with:

   ```sh
   npx skills add OWNER/REPO --skill SKILL --agent codex --copy
   ```

   Run this only from that scratch project. If the CLI needs interactive input,
   fetch the repository source into the same scratch directory and inspect the
   selected skill directly. Do not use global installation,
   automatic confirmation flags, bulk updates or removals against the curated
   library. Do not execute an unreviewed skill or its scripts as part of fetching.
5. Review the candidate as a patch: inspect content and dependencies, exclude
   private data, preserve license/attribution and compare an existing same-name
   skill before replacing it. The local library is authoritative. Historical
   upstream provenance is in `~/.agents/docs/provenance/skill-lock.v3.json`, not
   an active installer lock. Never recreate global-manager ownership for these
   locally maintained paths.
6. Apply the requested reviewed skill sources to the shared library. Keep
   account data and private evidence outside it. Add a native discovery entry when
   required, then validate metadata, dependencies, resource paths and native
   discovery. Keep vendor/plugin managers separate from personal skills.
7. Report the installed capability and validation, or continue the user's task
   directly when no suitable skill exists. Retain/remove scratch data according
   to its ownership; never delete legacy user skill/config copies without the
   required retirement approval.

[Skills CLI reference](https://github.com/vercel-labs/skills/blob/main/docs/commands.md).
