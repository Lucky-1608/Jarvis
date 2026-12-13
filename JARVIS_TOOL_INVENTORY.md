# JARVIS OS — TOOL INVENTORY

Verified by loading builtins plus all 29 plugin `setup()` hooks on 2026-12-13, without Graphify and without learned tools: **127 tools**. The five `memory` graph tools were not instantiated because Graphify was not started. Their source metadata has no explicit risk, so they default to `low`. Adding those five restores **132** tools.

## 1. Summary by Category & Risk Level

- **Categories (127 loaded + 5 graph tools from source)**: `analytics` (3), `code` (6), `communication` (15), `custom` (23), `desktop` (12), `file` (20), `memory` (5, not loaded this run), `research` (10), `support` (1), `system` (25), `web` (12)
- **Risk on the 127 loaded tools**: `high` (26), `low` (91), `medium` (9), `prohibited` (1)
- **Risk if the five default-low graph tools are included**: `high` (26), `low` (96), `medium` (9), `prohibited` (1)
- **Policy notes**: `v_nexus_api_call` metadata is `high`; `PolicyEngine` still classifies GET as `low` and POST/PATCH/DELETE as `high`. `GitHubReviewTool` and `PublishMarkdownTool` metadata are `high`.

## 2. Complete Tool Registry

| Tool Name | Category | Risk Level | Description |
|---|---|---|---|
| `analyze_csv` | `analytics` | `low` | Analyze supplied CSV using the read-only analytics engine and return actual query results. |
| `calculator` | `analytics` | `low` | Safely evaluate mathematical expressions (arithmetic, sqrt, log, trig, pi, e). |
| `unit_converter` | `analytics` | `low` | Convert values between standard units (c/f, km/mi, m/ft, kg/lb, mb/gb). |
| `DependencyScannerTool` | `code` | `low` | Audit Python and frontend dependency manifests for unpinned or risky versions. |
| `GitHubPRTool` | `code` | `high` | Create a pull request on GitHub. |
| `GitHubReviewTool` | `code` | `high` | Submit a GitHub pull request review (`COMMENT`, `APPROVE`, or `REQUEST_CHANGES`). Requires `GITHUB_TOKEN`. COMMENT and REQUEST_CHANGES require a body. |
| `JupyterExecutionTool` | `code` | `prohibited` | Code execution is prohibited in-process and requires an isolated sandbox. |
| `SecretsDetectorTool` | `code` | `low` | Scan authorized workspace source files for leaked API keys or private keys. |
| `StaticAnalysisTool` | `code` | `low` | Run Bandit static security analysis on an authorized workspace path. |
| `contacts_get_details` | `communication` | `low` | Get full details for a specific contact by resource name. |
| `contacts_list_all` | `communication` | `low` | List all Google Contacts with pagination. |
| `contacts_search` | `communication` | `low` | Search Google Contacts by name, email, or phone number. |
| `gmail_draft_message` | `communication` | `low` | Create an email draft in Gmail without sending it. The draft will appear in the user's Drafts folder. |
| `gmail_get_labels` | `communication` | `low` | List all Gmail labels (Inbox, Sent, Spam, custom labels, etc.). |
| `gmail_get_unread_count` | `communication` | `low` | Get the count of unread emails in Gmail, optionally filtered by label. |
| `gmail_list_messages` | `communication` | `low` | Search and list emails in Gmail. Use Gmail search syntax for the query (e.g., 'from:john@example.com', 'subject:invoice', 'is:unread', 'after:2024/01/01 before:2024/12/31'). Returns message summaries. |
| `gmail_modify_labels` | `communication` | `low` | Add or remove labels from Gmail messages. Common uses: archive (remove INBOX), mark as read (remove UNREAD), mark as unread (add UNREAD), star (add STARRED). |
| `gmail_read_message` | `communication` | `low` | Read the full content of a specific email by its message ID. Returns subject, sender, body text, and attachments list. |
| `gmail_reply_to_message` | `communication` | `high` | Reply to a specific email thread in Gmail. Uses the thread ID to maintain conversation context. |
| `gmail_send_message` | `communication` | `high` | Compose and send an email via Gmail. Requires recipient, subject, and body. |
| `mobile_make_call` | `communication` | `high` | Initiate a phone call natively from the connected mobile companion app. |
| `mobile_send_sms` | `communication` | `high` | Send an SMS message natively from the connected mobile companion app. |
| `telegram_send_message` | `communication` | `low` | Send a message to Telegram via local bridge (port 3003). |
| `whatsapp_send_message` | `communication` | `low` | Send a message to WhatsApp via local bridge (port 3002). |
| `calendar_check_availability` | `custom` | `low` | Check free/busy status for a given time range. Useful for finding open slots or checking if a time is available. |
| `calendar_create_event` | `custom` | `high` | Create a new Google Calendar event with title, time, attendees, and location. |
| `calendar_delete_event` | `custom` | `high` | Delete a Google Calendar event by its ID. |
| `calendar_get_agenda` | `custom` | `low` | Get today's agenda as a formatted summary. Shows all events for the rest of today. |
| `calendar_get_event` | `custom` | `low` | Get full details of a specific Google Calendar event by its ID. |
| `calendar_list_calendars` | `custom` | `low` | List all calendars the user has access to (primary, shared, subscribed). |
| `calendar_list_events` | `custom` | `low` | List upcoming Google Calendar events. Can filter by date range. Defaults to showing events for the rest of today and next 7 days. |
| `calendar_update_event` | `custom` | `high` | Update an existing Google Calendar event (title, time, location, description, attendees). |
| `daily_briefing` | `custom` | `low` | Generate a comprehensive morning briefing (calendar events, unread emails). |
| `google_search_all` | `custom` | `low` | Search for a query across both Gmail and Google Drive simultaneously. |
| `meeting_prep` | `custom` | `low` | Generate a preparation document for a specific calendar event. |
| `schedule_reminder` | `custom` | `low` | Schedule an in-app reminder for the authenticated user at a specific time. |
| `sheets_append_row` | `custom` | `high` | Append a row of data to the end of a Google Spreadsheet sheet. |
| `sheets_create` | `custom` | `low` | Create a new Google Spreadsheet. |
| `sheets_list_sheets` | `custom` | `low` | List all sheets (tabs) in a Google Spreadsheet. |
| `sheets_read_range` | `custom` | `low` | Read a range of cells from a Google Spreadsheet. Returns the data as a formatted table. |
| `sheets_write_range` | `custom` | `high` | Write data to a range of cells in a Google Spreadsheet. |
| `tasks_create_task` | `custom` | `low` | Create a new task in a Google Tasks list. |
| `tasks_delete_task` | `custom` | `high` | Delete a task from Google Tasks. |
| `tasks_get_tasks` | `custom` | `low` | Get tasks from a specific Google Tasks task list. |
| `tasks_list_tasklists` | `custom` | `low` | List all Google Tasks task lists for the user. |
| `tasks_update_task` | `custom` | `low` | Update a task (e.g., mark as completed, change title/notes). |
| `v_nexus_api_call` | `custom` | `low` for GET, `high` for POST/PATCH/DELETE | Call the V-Nexus / LifeOS API. Policy classifies reads as low and writes as high. Task statuses are Todo, In Progress, and Done. |
| `analyze_screen` | `desktop` | `low` | Take a screenshot and analyze it with AI vision to understand what's on screen. |
| `desktop_keyboard_hotkey` | `desktop` | `medium` | Press a combination of keys (e.g., ctrl, c). |
| `desktop_keyboard_type` | `desktop` | `medium` | Type Unicode text character-by-character into a verified window using native SendInput. |
| `desktop_mouse_click` | `desktop` | `medium` | Click the mouse. Optionally move to coordinates first. |
| `desktop_mouse_move` | `desktop` | `medium` | Move the mouse cursor to specific coordinates. |
| `desktop_screen_capture` | `desktop` | `medium` | Capture a screenshot of a monitor or region using the native Win32 engine. |
| `desktop_scroll` | `desktop` | `medium` | Scroll mouse wheel up (positive clicks) or down (negative clicks). |
| `desktop_uia_inspect` | `desktop` | `low` | Inspect the focused UI control and Microsoft UI Automation accessibility tree. |
| `desktop_window_manager` | `desktop` | `medium` | Enumerate, inspect, activate, or position open desktop windows. |
| `find_element` | `desktop` | `low` | Find a specific button, text, menu, or UI element on screen. |
| `read_screen_error` | `desktop` | `low` | Capture the screen and check for any error messages, warnings, or issues. |
| `take_screenshot` | `desktop` | `low` | Capture a screenshot of the entire screen or the active window. |
| `DocumentParserTool` | `file` | `low` | Extract structured text or rows from authorized workspace CSV, TXT, MD, JSON, or PDF files. |
| `PublishMarkdownTool` | `file` | `high` | Append markdown to a Notion page as block children (headings, paragraphs, lists, quotes, fenced code). Requires `NOTION_API_KEY`. |
| `docs_append` | `file` | `high` | Append text to the end of an existing Google Doc. |
| `docs_create` | `file` | `high` | Create a new Google Doc with a title and optional initial content. |
| `docs_read` | `file` | `low` | Read the full content of a Google Doc as plain text. |
| `docs_search` | `file` | `low` | Search for Google Docs by title. Returns a list of matching documents. |
| `drive_create_folder` | `file` | `low` | Create a new folder in Google Drive. |
| `drive_get_file_info` | `file` | `low` | Get detailed metadata for a Google Drive file (size, owner, sharing, modified date). |
| `drive_list_recent` | `file` | `low` | List recently modified files in Google Drive. |
| `drive_read_file` | `file` | `low` | Read the content of a file from Google Drive. Automatically exports Google Docs to plain text and Google Sheets to CSV. For binary files (images, PDFs), returns metadata only. |
| `drive_search_files` | `file` | `low` | Search for files in Google Drive by name, content, or type. Uses Drive search query syntax (e.g., "name contains 'invoice'", "mimeType='application/pdf'", "fullText contains 'budget'"). |
| `drive_share_file` | `file` | `high` | Share a Google Drive file with specific people or make it publicly accessible. |
| `drive_upload_file` | `file` | `high` | Upload a local file to Google Drive. |
| `list_directory` | `file` | `low` | List the contents of an authorized directory within the workspace. |
| `list_files` | `file` | `low` | List files and directories in a given path. |
| `read_file` | `file` | `low` | Read the text content of an authorized file within the workspace. |
| `read_obsidian_note` | `file` | `medium` | Read the contents of a markdown note from the user's Obsidian vault. |
| `search_files` | `file` | `low` | Search for files matching a name pattern in a directory. |
| `sync_obsidian_note` | `file` | `medium` | Create or update a markdown note in the user's Obsidian vault. It is idempotent. |
| `write_file` | `file` | `high` | Write text content to a file inside the authorized workspace. |
| `graph_add_project` | `memory` | `low` | Add a new project to the knowledge graph registry |
| `graph_build` | `memory` | `high` | Build or rebuild the knowledge graph from a project directory. This parses all code files using AST analysis and creates a queryable knowledge graph |
| `graph_explain` | `memory` | `low` | Get detailed information about a specific entity in the knowledge graph including its type, source file, community, and all connections |
| `graph_path` | `memory` | `low` | Find how two entities are connected in the knowledge graph, showing the shortest path between them |
| `graph_query` | `memory` | `low` | Search the knowledge graph for entities, concepts, and code structures matching a query |
| `GenerateImageTool` | `research` | `low` | Generate an image using OpenAI DALL-E. |
| `GraphQueryTool` | `research` | `low` | Query real entities and neighbors from the Jarvis Graphify knowledge graph. |
| `VectorSearchTool` | `research` | `low` | Perform real semantic search across persisted Jarvis memory. |
| `WebScraperTool` | `research` | `low` | Scrape basic text from a webpage. |
| `WebSearchTool` | `research` | `low` | Search the web for a query and return a summarized markdown report. |
| `market_analysis` | `research` | `low` | Fetch real-time stock market data, crypto prices, and technical signals (Buy/Hold/Sell) for Indian indices/stocks (Nifty, Sensex, Reliance), US equities (Nvidia, Apple), and crypto (Bitcoin). Calculates 5-day / 15-period SMA momentum without requiring any API keys. |
| `youtube_get_transcript` | `research` | `low` | Get the transcript/captions of a YouTube video. Uses the youtube-transcript-api library for auto-generated and manual captions. |
| `youtube_get_video_info` | `research` | `low` | Get detailed information about a YouTube video (title, description, duration, views, likes, channel). |
| `youtube_list_playlists` | `research` | `low` | List the authenticated user's YouTube playlists. |
| `youtube_search` | `research` | `low` | Search YouTube for videos by query. Returns video titles, URLs, channels, and descriptions. |
| `customer_orders` | `support` | `low` | Read authorized order records for a customer using their customer ID. |
| `DockerBuildTool` | `system` | `high` | Build a docker image. |
| `DockerRunTool` | `system` | `high` | Run a docker container. |
| `NetworkScannerTool` | `system` | `high` | Check whether specific TCP ports are open on an authorized public host. |
| `SQLQueryTool` | `system` | `high` | Execute a SQL query against the configured database. |
| `check_system_health` | `system` | `low` | Check the health of Jarvis subsystems, including external AI provider API keys (OpenAI, Gemini, Groq, etc.), memory stats, and router metrics. Use this tool when the user asks if API keys are working or if the system is healthy. |
| `claude_code` | `system` | `low` | Trigger a Claude Code session with a task on the master laptop. |
| `close_app` | `system` | `high` | Close a desktop application by name, or close the current active app/window when app_name is 'current', 'active', or 'this app'. CRITICAL: You MUST call this tool EVERY SINGLE TIME the user asks to close an app, even if you just closed it in the previous turn. Do NOT rely on chat history to skip calling this tool, and NEVER say you closed it without actually emitting this tool call. |
| `desktop_show_notification` | `system` | `low` | Display a native operating system notification toast on the connected PC / desktop companion app. |
| `get_datetime` | `system` | `low` | Get the current date, time, and timezone. |
| `get_system_stats` | `system` | `low` | Get basic system information (OS, CPU architecture, etc.). |
| `mobile_get_battery` | `system` | `low` | Retrieve the battery level and charging status from the mobile companion app. |
| `mobile_get_location` | `system` | `low` | Retrieve the current GPS location from the mobile companion app. |
| `mobile_read_screen` | `system` | `low` | Read UI elements and text currently visible on the mobile companion app screen. |
| `mobile_scroll` | `system` | `low` | Scroll the screen on the connected mobile companion app. |
| `mobile_show_notification` | `system` | `low` | Display a native push notification on the mobile companion app. |
| `mobile_tap` | `system` | `low` | Tap a specific (x, y) coordinate on the connected mobile companion app screen. |
| `mobile_type` | `system` | `low` | Type text using the connected mobile companion app. Usually requires a text field to be focused first. |
| `n8n_workflows` | `system` | `low` | Manage n8n workflows. Use this tool to list, create, get, or update workflows in the local n8n instance. |
| `open_app` | `system` | `low` | Open/launch an application by name on the user's PC or Mobile device, optionally navigating to a URL if it is a browser. CRITICAL: You MUST call this tool EVERY SINGLE TIME the user asks to explicitly 'open' an app. However, if the user asks you to find information, answer a question, or summarize search results from the internet, DO NOT use this tool. Use the `web_search` tool instead. |
| `play_music` | `system` | `low` | Plays a requested song by resolving it to a YouTube Music link and sending it to the device. |
| `press_key` | `system` | `low` | Send a keyboard shortcut or keypress to the active window. Useful for closing tabs (ctrl+w), switching tabs (ctrl+tab), or saving (ctrl+s). |
| `run_command` | `system` | `high` | Execute a shell/terminal command and return the output. Use with caution. |
| `stage_skill_for_review` | `system` | `high` | Creates a new git branch, commits the file, pushes it, and opens a Pull Request using a GitHub Token. |
| `system_info` | `system` | `low` | Get current system information including CPU, RAM, disk usage, and OS details. |
| `test_internal_apis` | `system` | `low` | Discover and test all local backend APIs of JARVIS. |
| `browser_click` | `web` | `low` | Click on a web element using a CSS or XPath selector. |
| `browser_extract` | `web` | `low` | Extract the current page's content as text or HTML. |
| `browser_fill` | `web` | `low` | Type text into a form input or text area in the browser. |
| `browser_navigate` | `web` | `low` | Open a browser and navigate to a URL. |
| `fetch_url` | `web` | `low` | Fetch content from a URL and return the text. Useful for reading web pages and APIs. |
| `fetch_url_content` | `web` | `low` | Fetch the text content of a given URL. |
| `get_crypto_price` | `web` | `low` | Get the current price of a cryptocurrency in USD. |
| `get_weather` | `web` | `low` | Retrieve real-time weather conditions for a city using Open-Meteo. |
| `image_search` | `web` | `low` | Search the web for images matching a query. Returns direct image URLs. CRITICAL: Always include the retrieved image URLs in markdown format ![title](url) in your final response so companion apps, WhatsApp, and Telegram can display and render the images for the user. |
| `reddit_search` | `web` | `low` | Search Reddit for posts matching a query (requires rdt-cli to be installed). |
| `twitter_search` | `web` | `low` | Search Twitter for tweets matching a query (requires twitter-cli to be installed). |
| `web_search` | `web` | `low` | Search the web for information using DuckDuckGo. Returns relevant results. |
