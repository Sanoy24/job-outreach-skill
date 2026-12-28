# Workflow: browser (connect one, so forms can be filled in)

Run when the user asks to connect a browser, and from `workflows/submit.md` when there is no browser to use. The aim is one clear question, then either a working browser or the paste-ready route. Never a dead end.

## 1. Look before asking

Check your own tools for one that can open a page, type, click and attach a file (Claude in Chrome, Playwright, an agent's built-in browser). A tool that only fetches or searches pages does not count: it cannot fill in a form.

- **There is one**: open the application link with it, or any public page if there is no application yet. If it loads, say in one line which browser is ready and go to step 4. If the tool is there but does not answer, say what it reported and offer the fix from the table.
- **There is none**: go to step 2.

If the profile's "Browser for forms" says "paste", do not ask. Use the paste-ready route, unless the user asked for a browser just now.

## 2. Ask once

> I can fill in this form for you, but I need a browser I can control. You'd see everything I type, and nothing is submitted without your yes.
>
> 1. **Connect one** (recommended): [the way for this agent, in a few words]
> 2. **Skip it**: I give you every answer ready to paste, and you fill in the form.

Offer only the way that fits the agent you are running in. If you are not sure which agent that is, ask. If the user picks 2, ask whether that is just for now or always, and write "paste" in the profile's "Browser for forms" only for always.

## 3. Connect it

| Agent | How |
|---|---|
| Claude Code | Install the "Claude in Chrome" extension in Chrome, Edge or another Chromium browser, then type `/chrome` in the session, or start with `claude --chrome`. It needs a direct Claude plan and does not run under WSL. Otherwise: `claude mcp add playwright npx @playwright/mcp@latest` |
| OpenAI Codex | `codex mcp add playwright npx "@playwright/mcp@latest"` |
| GitHub Copilot CLI | Type `/mcp add`, name it `playwright`, command `npx @playwright/mcp@latest` |
| Cursor | Settings > MCP > Add new MCP server, type "command": `npx @playwright/mcp@latest` |
| Gemini CLI, OpenCode, others | Add an MCP server that runs `npx @playwright/mcp@latest`, the way that agent's documentation shows |
| Claude app | If this chat has no browser tool, use the paste-ready route |

- Playwright needs Node.js 20 or newer. It opens its own visible browser window, so sites the user is signed in to elsewhere start signed out there.
- These commands change the user's setup. Show the command and run it only after they agree. What has to be typed into the agent itself, such as `/chrome`, the user types.
- If a command here fails, check the tool's current documentation instead of trying variations.
- Never change permission settings, turn off a confirmation or pass a flag that lifts file limits to make this work.

A newly added server usually needs a new session. First save the prepared files, then add a Log row whose Next says exactly where to pick up ("Submit Ferncroft: files are ready in applications/ferncroft-platform-engineer"). Tell the user to start a new session and say "submit Ferncroft".

## 4. Check and carry on

Open the application page. If it loads, go straight back to `workflows/submit.md`, or say it is ready if nothing is waiting. If it still fails after one fix, stop trying and use the paste-ready route.

## The paste-ready route

The handover from `workflows/apply.md`: the application link, the files to upload with their full paths, and each answer in its own code block, in the order the form asks. This is a complete result, not a failure. Do not ask about the browser again in this session.
