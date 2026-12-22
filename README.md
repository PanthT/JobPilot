# JobPilot · local Canadian application dashboard

Double-click **Start.command** on macOS. If Finder does not launch the file, open Terminal in this folder and run `bash Start.command`. Use Python 3.12, or a supported Python 3.11+ installation, and [Ollama](https://ollama.com/download/mac). First launch needs internet access for Python packages and Chromium. It runs isolated tests before opening http://127.0.0.1:8765. The tests simulate submission to a fake company and never send an application. Keep the Terminal window open. Use Stop in the dashboard before quitting with Control-C.

## Choose an engine

Start with **Offline self-check**. Then select an installed model, click **Test model** and run **Search only**. The picker reads installed local tags from Ollama. If none appear, open Ollama, pull one model in Terminal and click **Refresh models**. No API key, model subscription or Codex session is needed.

| Optional model | Terminal command |
| --- | --- |
| Qwen 2.5 7B | `ollama pull qwen2.5:7b` |
| Mistral 7B | `ollama pull mistral:7b` |
| Qwen 3 8B | `ollama pull qwen3:8b` |
| DeepSeek R1 7B | `ollama pull deepseek-r1:7b` |
| Llama 3.2 3B | `ollama pull llama3.2:3b` |
| Gemma 3 4B | `ollama pull gemma3:4b` |

Models have different licenses and hardware needs. See [Qwen](https://ollama.com/library/qwen2.5:7b) and [Mistral](https://ollama.com/library/mistral:7b) for Apache-licensed options. Llama and Gemma are optional open-weight alternatives. Prefer an instruction model that reliably returns JSON. Thinking models can exceed the output budget. Use **Rules only** if no model is available. No weights are bundled.

LangChain's ChatOllama calls the local server at 127.0.0.1:11434. The model receives the job title, location, up to 8,500 description characters and a shortlist of verified experience statements. It selects up to two statements to emphasize and can flag a job for review. It has no browser tools. Only prewritten corresponding bullet rewrites and factual summary text enter the documents. The model cannot generate screening answers or loosen application rules. Model failure stops the run. Search the activity log for board errors or rejected output.

## Workflows

- **Search only** checks configured public Lever, Greenhouse and Ashby feeds. Results appear in Run activity. No tracker writes or uploads.
- **Prepare documents** makes a PDF, DOCX, posting JSON and cover letter in each eligible job folder. It verifies text, line widths, section order and 41 bullets. Check the layout in a PDF viewer before relying on unattended runs. Each employer and posting gets its own filename.
- **Apply live** opens supported hosted forms via Playwright, checks the destination, uploads the résumé, uses known answers and attempts submission. A blocked form may already have received an upload. Manual steps include logins, CAPTCHAs, unfamiliar questions and agreements. Review the next step in the tracker. A pending or uncertain application is never automatically retried. Receipt detection is conservative. Check the employer portal before reconciling uncertain applications.
- **Every 6 hours** runs immediately and repeats while the server runs and the Mac is awake. Closing the browser alone does not stop it. Stop cancels repeats and requests a safe stop between jobs or before submission. It cannot recall an upload or a click in progress. Restarting the server clears schedules and defaults to Search only. The existing Codex schedule is independent. Pause that schedule before running either writing mode to avoid duplicate work or concurrent submissions.

## Files and configuration

The shared source folder is ~/Documents/Codex/2026-12-18/can/outputs/Job-Search. Keep the original Panth_Thakkar_DEC_2026_Resume_Updated.pdf, CANDIDATE-PROFILE.txt, Job-Applications.xlsx and application-log.txt together. To move them set JOBPILOT_ROOT to the absolute path of the copied folder before launch. The résumé checksum and bullet mapping are specific to this candidate. Changing the original requires reviewing both. Keep this code and the tracker private. The source includes personal résumé evidence. Logs and documents stay on disk. Employer feeds and applications require internet access.

Keep Excel closed during writes. Paired backups are in .jobrunner-backups in the data folder. The runner stops on inconsistent trackers. Reconcile both before restarting. Never erase pending attempts. The lock coordinates instances of this runner only.

Edit settings.json to add trusted employer board slugs, preserving capitalization. Only use boards permitting automated access. The 17 defaults are starting points and may change. Custom domains, Workable, SmartRecruiters, aggregators and login-only pages are outside the built-in adapters. English matching rules can miss jobs and misread eligibility. There is no salary floor or application quota.

- reviewed_matches lists exact job keys from search that you independently verified. This overrides ordinary fit filters.
- resume_drafts enables previously blocked drafts by exact key. First confirm the draft was never submitted, then remove the key after use.
- answers maps a job key to exact lower-case labels and verified strings. Never enter credentials or sensitive identifiers. For example, {"lever-example-abc":{"when are you available?":"Immediately"}}.
