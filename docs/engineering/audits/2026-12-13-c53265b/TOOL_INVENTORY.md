# Runtime tool inventory at c53265b

## Census

- 138 direct Python `Tool` subclasses were found. The initialized brain
  exposed **132 enabled names backed by 132 distinct implementation sites**.
  The authenticated tool API returned the same count. There were 29 loaded
  plugin packages. By implementation location, 73 tools came from plugins,
  43 from `jarvis/tools`, 12 from automation and 4 from vision.
- **5 current implementations** entered `execute` during the 72-test run.
  Another observed entry belonged to the shadowed built-in file reader.
  **127 current implementations** had no entry observed by that trace.
  Additional audit probes are identified separately. No production usage
  logs were collected.
- **38 names** had no whole-name reference outside their implementation
  file in the tracked Python, TS, TSX, JS, Kotlin and Rust application
  sources. These are candidates for review. Runtime schemas, selection by
  a model or a direct API request can still reach them.
- **0 of 132** override the base `Tool.verify` method. The generic verifier
  can label a result verified for a tool declaring no side effects.
  118 descriptors declare `none`, including some external actions. See
  [security findings](SECURITY_FINDINGS.md) for why that matters.

## Registration and permissions

`jarvis/brain/jarvis_brain.py:169-201` loads built-ins, graph tools, plugin
packages and approved learned tools. `jarvis/tools/registry.py:28-47`
permits replacement by default. Startup logged three overrides.

| Name or class | Source location | Disposition |
| --- | --- | --- |
| `read_file` | `jarvis/tools/builtin/system_tools.py:1137` | Replaced by the file manager plugin. Test coverage of the original class does not cover the active class. |
| `write_file` | `jarvis/tools/builtin/system_tools.py:1202` | Replaced by the file manager plugin. The approved-write test uses the active class. |
| `youtube_search` | `jarvis/tools/builtin/social_tools.py:118` | Replaced by the Google YouTube plugin. Account and local binary requirements differ. |
| `DelegateTaskTool` | `jarvis/tools/builtin/team_tools.py:25,126` | Factory exists but no production caller was found. The workflow uses internal assistance. |
| `MCPProxyTool` | `jarvis/tools/mcp_adapter.py:92` | Requires explicit server registration and discovery. |
| `RESTApiTool` | `jarvis/tools/rest_adapter.py:18` | Adapter template with no default instance in the observed registry. |

Risk uses the declared level followed by the policy result for empty
arguments when they differ. Actual calls are reclassified after validation
in `jarvis/server/routes/tools.py:139-169` and `jarvis/security/policy.py:252-298`.
An empty-argument policy value is not an authorization decision.

| Risk | Declared | Empty arguments |
| --- | ---: | ---: |
| low | 97 | 71 |
| medium | 9 | 41 |
| high | 25 | 19 |
| prohibited | 1 | 1 |

## Per-tool evidence

The site is the active class's execute method. “Suite” records entry only.
“Refs” counts other production source files mentioning the exact tool name.
Status covers the behavior explicitly noted. For names without a dedicated
behavioral assertion the status remains conservative. A disabled or prohibited
capability should never be exercised just to raise coverage.
For the four simulated or deferred tools, NOT_IMPLEMENTED describes
the missing external operation. Matrix rows E09–E12 classify the current
success reporting as BROKEN. B04 is the earlier approved-file regression
rerun under T02, `tests/test_security_and_e2e.py:97` (matrix R07).

| Name | Category | Execute site | Risk | Declared effect | Suite | Refs | Status and evidence |
| --- | --- | --- | --- | --- | --- | ---: | --- |
| `analyze_csv` | analytics | `jarvis/tools/builtin/workflow_tools.py:48` | low | `none` | Yes | 3 | IMPLEMENTED_NOT_VERIFIED |
| `calculator` | analytics | `jarvis/tools/builtin/utility_tools.py:91` | low | `none` | Yes | 6 | VERIFIED_WORKING · P3 · 2 + 3 = 5 |
| `unit_converter` | analytics | `jarvis/tools/builtin/utility_tools.py:201` | low | `none` | — | 1 | VERIFIED_WORKING · P3 · 1 km = 1,000 m |
| `DependencyScannerTool` | code | `jarvis/plugins/security_scanner/tools.py:60` | low | `none` | — | 2 | IMPLEMENTED_NOT_VERIFIED |
| `GitHubPRTool` | code | `jarvis/plugins/github_integration/tools.py:22` | high | `none` | — | 3 | IMPLEMENTED_NOT_VERIFIED |
| `GitHubReviewTool` | code | `jarvis/plugins/github_integration/tools.py:55` | low | `none` | — | 2 | NOT_IMPLEMENTED · P3 · deferred success |
| `JupyterExecutionTool` | code | `jarvis/plugins/jupyter_kernel/tools.py:28` | prohibited | `code_exec` | — | 3 | IMPLEMENTED_NOT_VERIFIED · Policy prohibits execution |
| `SecretsDetectorTool` | code | `jarvis/plugins/security_scanner/tools.py:76` | low | `none` | — | 2 | IMPLEMENTED_NOT_VERIFIED |
| `StaticAnalysisTool` | code | `jarvis/plugins/security_scanner/tools.py:29` | low | `none` | — | 2 | IMPLEMENTED_NOT_VERIFIED |
| `contacts_get_details` | communication | `jarvis/plugins/google_contacts/tools.py:105` | low | `none` | — | 0 | IMPLEMENTED_NOT_VERIFIED |
| `contacts_list_all` | communication | `jarvis/plugins/google_contacts/tools.py:144` | low | `none` | — | 0 | IMPLEMENTED_NOT_VERIFIED |
| `contacts_search` | communication | `jarvis/plugins/google_contacts/tools.py:59` | low | `none` | — | 0 | IMPLEMENTED_NOT_VERIFIED |
| `gmail_draft_message` | communication | `jarvis/plugins/google_gmail/tools.py:348` | low → medium | `none` | — | 1 | IMPLEMENTED_NOT_VERIFIED |
| `gmail_get_labels` | communication | `jarvis/plugins/google_gmail/tools.py:455` | low | `none` | — | 0 | IMPLEMENTED_NOT_VERIFIED |
| `gmail_get_unread_count` | communication | `jarvis/plugins/google_gmail/tools.py:559` | low | `none` | — | 0 | IMPLEMENTED_NOT_VERIFIED |
| `gmail_list_messages` | communication | `jarvis/plugins/google_gmail/tools.py:115` | low | `none` | — | 0 | IMPLEMENTED_NOT_VERIFIED |
| `gmail_modify_labels` | communication | `jarvis/plugins/google_gmail/tools.py:503` | low → medium | `none` | — | 1 | IMPLEMENTED_NOT_VERIFIED |
| `gmail_read_message` | communication | `jarvis/plugins/google_gmail/tools.py:221` | low | `none` | — | 0 | IMPLEMENTED_NOT_VERIFIED |
| `gmail_reply_to_message` | communication | `jarvis/plugins/google_gmail/tools.py:403` | high | `none` | — | 1 | IMPLEMENTED_NOT_VERIFIED |
| `gmail_send_message` | communication | `jarvis/plugins/google_gmail/tools.py:290` | high | `none` | — | 1 | IMPLEMENTED_NOT_VERIFIED |
| `mobile_make_call` | communication | `jarvis/tools/builtin/mobile_tools.py:320` | high | `none` | — | 1 | IMPLEMENTED_NOT_VERIFIED |
| `mobile_send_sms` | communication | `jarvis/tools/builtin/mobile_tools.py:275` | high | `none` | — | 1 | IMPLEMENTED_NOT_VERIFIED |
| `telegram_send_message` | communication | `jarvis/plugins/messenger_bridge/tools.py:115` | low → medium | `none` | — | 1 | IMPLEMENTED_NOT_VERIFIED |
| `whatsapp_send_message` | communication | `jarvis/plugins/messenger_bridge/tools.py:48` | low → medium | `none` | — | 1 | IMPLEMENTED_NOT_VERIFIED |
| `calendar_check_availability` | custom | `jarvis/plugins/google_calendar/tools.py:379` | low | `none` | — | 0 | IMPLEMENTED_NOT_VERIFIED |
| `calendar_create_event` | custom | `jarvis/plugins/google_calendar/tools.py:196` | high → medium | `none` | — | 2 | IMPLEMENTED_NOT_VERIFIED |
| `calendar_delete_event` | custom | `jarvis/plugins/google_calendar/tools.py:336` | high | `none` | — | 1 | IMPLEMENTED_NOT_VERIFIED |
| `calendar_get_agenda` | custom | `jarvis/plugins/google_calendar/tools.py:477` | low | `none` | — | 1 | IMPLEMENTED_NOT_VERIFIED |
| `calendar_get_event` | custom | `jarvis/plugins/google_calendar/tools.py:147` | low | `none` | — | 1 | IMPLEMENTED_NOT_VERIFIED |
| `calendar_list_calendars` | custom | `jarvis/plugins/google_calendar/tools.py:437` | low | `none` | — | 0 | IMPLEMENTED_NOT_VERIFIED |
| `calendar_list_events` | custom | `jarvis/plugins/google_calendar/tools.py:88` | low | `none` | — | 1 | IMPLEMENTED_NOT_VERIFIED |
| `calendar_update_event` | custom | `jarvis/plugins/google_calendar/tools.py:271` | high → medium | `none` | — | 1 | IMPLEMENTED_NOT_VERIFIED |
| `daily_briefing` | custom | `jarvis/plugins/google_briefing/tools.py:45` | low | `none` | — | 0 | IMPLEMENTED_NOT_VERIFIED |
| `google_search_all` | custom | `jarvis/plugins/google_search_all/tools.py:41` | low | `none` | — | 0 | IMPLEMENTED_NOT_VERIFIED |
| `meeting_prep` | custom | `jarvis/plugins/google_briefing/tools.py:128` | low | `none` | — | 0 | IMPLEMENTED_NOT_VERIFIED |
| `schedule_reminder` | custom | `jarvis/tools/builtin/workflow_tools.py:75` | low → medium | `write_local` | — | 1 | IMPLEMENTED_NOT_VERIFIED |
| `sheets_append_row` | custom | `jarvis/plugins/google_sheets/tools.py:247` | high → medium | `none` | — | 1 | IMPLEMENTED_NOT_VERIFIED |
| `sheets_create` | custom | `jarvis/plugins/google_sheets/tools.py:149` | low → medium | `none` | — | 1 | IMPLEMENTED_NOT_VERIFIED |
| `sheets_list_sheets` | custom | `jarvis/plugins/google_sheets/tools.py:198` | low | `none` | — | 0 | IMPLEMENTED_NOT_VERIFIED |
| `sheets_read_range` | custom | `jarvis/plugins/google_sheets/tools.py:42` | low | `none` | — | 0 | IMPLEMENTED_NOT_VERIFIED |
| `sheets_write_range` | custom | `jarvis/plugins/google_sheets/tools.py:97` | high → medium | `none` | — | 1 | IMPLEMENTED_NOT_VERIFIED |
| `tasks_create_task` | custom | `jarvis/plugins/task_calendar/tools.py:128` | low → medium | `none` | — | 1 | IMPLEMENTED_NOT_VERIFIED |
| `tasks_delete_task` | custom | `jarvis/plugins/task_calendar/tools.py:236` | high | `none` | — | 1 | IMPLEMENTED_NOT_VERIFIED |
| `tasks_get_tasks` | custom | `jarvis/plugins/task_calendar/tools.py:77` | low | `none` | — | 0 | IMPLEMENTED_NOT_VERIFIED |
| `tasks_list_tasklists` | custom | `jarvis/plugins/task_calendar/tools.py:37` | low | `none` | — | 0 | IMPLEMENTED_NOT_VERIFIED |
| `tasks_update_task` | custom | `jarvis/plugins/task_calendar/tools.py:178` | low → medium | `none` | — | 1 | IMPLEMENTED_NOT_VERIFIED |
| `v_nexus_api_call` | custom | `jarvis/plugins/v_nexus/plugin.py:116` | high → low | `none` | — | 2 | IMPLEMENTED_NOT_VERIFIED · A16 · selector and policy only |
| `analyze_screen` | desktop | `jarvis/vision/vision_tools.py:106` | low → medium | `none` | — | 2 | IMPLEMENTED_NOT_VERIFIED |
| `desktop_keyboard_hotkey` | desktop | `jarvis/automation/desktop/tools.py:219` | medium | `device_control` | — | 1 | IMPLEMENTED_NOT_VERIFIED |
| `desktop_keyboard_type` | desktop | `jarvis/automation/desktop/tools.py:182` | medium | `device_control` | — | 2 | IMPLEMENTED_NOT_VERIFIED |
| `desktop_mouse_click` | desktop | `jarvis/automation/desktop/tools.py:94` | medium | `device_control` | — | 1 | IMPLEMENTED_NOT_VERIFIED |
| `desktop_mouse_move` | desktop | `jarvis/automation/desktop/tools.py:45` | medium | `device_control` | — | 1 | IMPLEMENTED_NOT_VERIFIED |
| `desktop_screen_capture` | desktop | `jarvis/automation/desktop/tools.py:390` | medium | `read_local` | — | 1 | IMPLEMENTED_NOT_VERIFIED |
| `desktop_scroll` | desktop | `jarvis/automation/desktop/tools.py:129` | medium | `device_control` | — | 1 | IMPLEMENTED_NOT_VERIFIED |
| `desktop_uia_inspect` | desktop | `jarvis/automation/desktop/tools.py:350` | low | `none` | — | 1 | IMPLEMENTED_NOT_VERIFIED |
| `desktop_window_manager` | desktop | `jarvis/automation/desktop/tools.py:281` | medium | `device_control` | — | 2 | IMPLEMENTED_NOT_VERIFIED |
| `find_element` | desktop | `jarvis/vision/vision_tools.py:145` | low | `none` | — | 3 | IMPLEMENTED_NOT_VERIFIED |
| `read_screen_error` | desktop | `jarvis/vision/vision_tools.py:178` | low | `none` | — | 1 | IMPLEMENTED_NOT_VERIFIED |
| `take_screenshot` | desktop | `jarvis/vision/vision_tools.py:50` | low → medium | `none` | — | 3 | IMPLEMENTED_NOT_VERIFIED |
| `docs_append` | file | `jarvis/plugins/google_docs/tools.py:177` | high → medium | `none` | — | 1 | IMPLEMENTED_NOT_VERIFIED |
| `docs_create` | file | `jarvis/plugins/google_docs/tools.py:115` | high → medium | `none` | — | 1 | IMPLEMENTED_NOT_VERIFIED |
| `docs_read` | file | `jarvis/plugins/google_docs/tools.py:71` | low | `none` | — | 0 | IMPLEMENTED_NOT_VERIFIED |
| `docs_search` | file | `jarvis/plugins/google_docs/tools.py:242` | low | `none` | — | 0 | IMPLEMENTED_NOT_VERIFIED |
| `DocumentParserTool` | file | `jarvis/plugins/document_parser/tools.py:27` | low | `none` | Yes | 4 | IMPLEMENTED_NOT_VERIFIED · P4 · disabled but resolvable |
| `drive_create_folder` | file | `jarvis/plugins/google_drive/tools.py:302` | low → medium | `none` | — | 1 | IMPLEMENTED_NOT_VERIFIED |
| `drive_get_file_info` | file | `jarvis/plugins/google_drive/tools.py:460` | low | `none` | — | 0 | IMPLEMENTED_NOT_VERIFIED |
| `drive_list_recent` | file | `jarvis/plugins/google_drive/tools.py:408` | low | `none` | — | 0 | IMPLEMENTED_NOT_VERIFIED |
| `drive_read_file` | file | `jarvis/plugins/google_drive/tools.py:137` | low | `none` | — | 0 | IMPLEMENTED_NOT_VERIFIED |
| `drive_search_files` | file | `jarvis/plugins/google_drive/tools.py:79` | low | `none` | — | 0 | IMPLEMENTED_NOT_VERIFIED |
| `drive_share_file` | file | `jarvis/plugins/google_drive/tools.py:357` | high | `none` | — | 1 | IMPLEMENTED_NOT_VERIFIED |
| `drive_upload_file` | file | `jarvis/plugins/google_drive/tools.py:222` | high → medium | `none` | — | 1 | IMPLEMENTED_NOT_VERIFIED |
| `list_directory` | file | `jarvis/plugins/file_manager/__init__.py:96` | low | `none` | — | 1 | IMPLEMENTED_NOT_VERIFIED |
| `list_files` | file | `jarvis/tools/builtin/system_tools.py:1094` | low | `none` | — | 1 | IMPLEMENTED_NOT_VERIFIED |
| `PublishMarkdownTool` | file | `jarvis/plugins/markdown_publisher/tools.py:20` | low → high | `none` | — | 3 | NOT_IMPLEMENTED · Source · deferred success |
| `read_file` | file | `jarvis/plugins/file_manager/__init__.py:29` | low | `none` | — | 3 | IMPLEMENTED_NOT_VERIFIED · Suite entered shadowed class |
| `read_obsidian_note` | file | `jarvis/tools/builtin/obsidian_tools.py:103` | medium | `write_local` | — | 0 | IMPLEMENTED_NOT_VERIFIED |
| `search_files` | file | `jarvis/tools/builtin/system_tools.py:1271` | low | `none` | — | 0 | IMPLEMENTED_NOT_VERIFIED |
| `sync_obsidian_note` | file | `jarvis/tools/builtin/obsidian_tools.py:53` | medium | `write_local` | — | 1 | IMPLEMENTED_NOT_VERIFIED |
| `write_file` | file | `jarvis/plugins/file_manager/__init__.py:63` | high | `write_local` | Yes | 2 | VERIFIED_WORKING · B04 · approved write + readback |
| `graph_add_project` | memory | `jarvis/tools/builtin/graph_tools.py:278` | low | `none` | — | 0 | IMPLEMENTED_NOT_VERIFIED |
| `graph_build` | memory | `jarvis/tools/builtin/graph_tools.py:229` | high | `none` | — | 0 | IMPLEMENTED_NOT_VERIFIED |
| `graph_explain` | memory | `jarvis/tools/builtin/graph_tools.py:116` | low | `none` | — | 0 | IMPLEMENTED_NOT_VERIFIED |
| `graph_path` | memory | `jarvis/tools/builtin/graph_tools.py:174` | low | `none` | — | 1 | IMPLEMENTED_NOT_VERIFIED |
| `graph_query` | memory | `jarvis/tools/builtin/graph_tools.py:62` | low | `none` | — | 1 | IMPLEMENTED_NOT_VERIFIED |
| `GenerateImageTool` | research | `jarvis/plugins/image_generation/tools.py:19` | low → medium | `none` | — | 3 | IMPLEMENTED_NOT_VERIFIED |
| `GraphQueryTool` | research | `jarvis/plugins/graph_query/tools.py:30` | low | `none` | — | 4 | BROKEN · P3 · constructor failed |
| `market_analysis` | research | `jarvis/tools/builtin/market_tools.py:211` | low | `none` | — | 0 | IMPLEMENTED_NOT_VERIFIED |
| `VectorSearchTool` | research | `jarvis/plugins/vector_memory/tools.py:25` | low | `none` | — | 3 | BROKEN · P3 · result shape failed |
| `WebScraperTool` | research | `jarvis/plugins/web_scraper/tools.py:18` | low | `none` | — | 2 | IMPLEMENTED_NOT_VERIFIED |
| `WebSearchTool` | research | `jarvis/plugins/web_search/tools.py:17` | low | `none` | — | 3 | IMPLEMENTED_NOT_VERIFIED |
| `youtube_get_transcript` | research | `jarvis/plugins/google_youtube/tools.py:202` | low | `none` | — | 0 | IMPLEMENTED_NOT_VERIFIED |
| `youtube_get_video_info` | research | `jarvis/plugins/google_youtube/tools.py:136` | low | `none` | — | 0 | IMPLEMENTED_NOT_VERIFIED |
| `youtube_list_playlists` | research | `jarvis/plugins/google_youtube/tools.py:259` | low | `none` | — | 0 | IMPLEMENTED_NOT_VERIFIED |
| `youtube_search` | research | `jarvis/plugins/google_youtube/tools.py:70` | low | `none` | — | 1 | IMPLEMENTED_NOT_VERIFIED · Overrides social implementation |
| `customer_orders` | support | `jarvis/tools/builtin/workflow_tools.py:20` | low | `none` | Yes | 1 | IMPLEMENTED_NOT_VERIFIED |
| `check_system_health` | system | `jarvis/tools/builtin/system_tools.py:59` | low | `none` | — | 1 | IMPLEMENTED_NOT_VERIFIED |
| `claude_code` | system | `jarvis/tools/builtin/system_tools.py:1515` | low → high | `none` | — | 1 | NOT_IMPLEMENTED · Source · simulated acknowledgement |
| `close_app` | system | `jarvis/tools/builtin/system_tools.py:595` | high | `none` | — | 6 | IMPLEMENTED_NOT_VERIFIED |
| `desktop_show_notification` | system | `jarvis/tools/builtin/system_tools.py:1641` | low → medium | `none` | — | 1 | IMPLEMENTED_NOT_VERIFIED |
| `DockerBuildTool` | system | `jarvis/plugins/docker_controller/tools.py:49` | high | `none` | — | 3 | IMPLEMENTED_NOT_VERIFIED |
| `DockerRunTool` | system | `jarvis/plugins/docker_controller/tools.py:20` | high | `none` | — | 3 | IMPLEMENTED_NOT_VERIFIED |
| `get_datetime` | system | `jarvis/tools/builtin/system_tools.py:1597` | low | `none` | — | 1 | IMPLEMENTED_NOT_VERIFIED |
| `get_system_stats` | system | `jarvis/plugins/system_controller/__init__.py:22` | low | `none` | — | 0 | IMPLEMENTED_NOT_VERIFIED |
| `mobile_get_battery` | system | `jarvis/tools/builtin/mobile_tools.py:229` | low | `none` | — | 1 | IMPLEMENTED_NOT_VERIFIED |
| `mobile_get_location` | system | `jarvis/tools/builtin/mobile_tools.py:196` | low | `none` | — | 1 | IMPLEMENTED_NOT_VERIFIED |
| `mobile_read_screen` | system | `jarvis/tools/builtin/mobile_tools.py:163` | low | `none` | — | 1 | IMPLEMENTED_NOT_VERIFIED |
| `mobile_scroll` | system | `jarvis/tools/builtin/mobile_tools.py:126` | low → medium | `none` | — | 1 | IMPLEMENTED_NOT_VERIFIED |
| `mobile_show_notification` | system | `jarvis/tools/builtin/mobile_tools.py:370` | low → medium | `none` | — | 1 | IMPLEMENTED_NOT_VERIFIED |
| `mobile_tap` | system | `jarvis/tools/builtin/mobile_tools.py:35` | low → medium | `none` | — | 1 | IMPLEMENTED_NOT_VERIFIED |
| `mobile_type` | system | `jarvis/tools/builtin/mobile_tools.py:81` | low → medium | `none` | — | 1 | IMPLEMENTED_NOT_VERIFIED |
| `n8n_workflows` | system | `jarvis/tools/builtin/n8n_tools.py:57` | low → medium | `none` | — | 1 | IMPLEMENTED_NOT_VERIFIED |
| `NetworkScannerTool` | system | `jarvis/plugins/network_scanner/tools.py:46` | high | `read_external` | — | 3 | IMPLEMENTED_NOT_VERIFIED |
| `open_app` | system | `jarvis/tools/builtin/system_tools.py:390` | low → medium | `none` | — | 6 | IMPLEMENTED_NOT_VERIFIED |
| `play_music` | system | `jarvis/tools/builtin/system_tools.py:1325` | low → medium | `none` | — | 1 | NOT_IMPLEMENTED · Source · simulated acknowledgement |
| `press_key` | system | `jarvis/tools/builtin/system_tools.py:950` | low → medium | `none` | — | 2 | IMPLEMENTED_NOT_VERIFIED |
| `run_command` | system | `jarvis/tools/builtin/system_tools.py:1015` | high | `none` | — | 3 | IMPLEMENTED_NOT_VERIFIED |
| `SQLQueryTool` | system | `jarvis/plugins/sql_connector/tools.py:19` | high | `none` | — | 4 | IMPLEMENTED_NOT_VERIFIED |
| `stage_skill_for_review` | system | `jarvis/tools/builtin/system_tools.py:1364` | high | `none` | — | 1 | IMPLEMENTED_NOT_VERIFIED |
| `system_info` | system | `jarvis/tools/builtin/system_tools.py:80` | low | `none` | — | 1 | IMPLEMENTED_NOT_VERIFIED |
| `test_internal_apis` | system | `jarvis/tools/builtin/system_tools.py:1536` | low | `none` | — | 0 | IMPLEMENTED_NOT_VERIFIED |
| `browser_click` | web | `jarvis/automation/browser/tools.py:73` | low → medium | `none` | — | 1 | IMPLEMENTED_NOT_VERIFIED |
| `browser_extract` | web | `jarvis/automation/browser/tools.py:144` | low → medium | `none` | — | 1 | IMPLEMENTED_NOT_VERIFIED |
| `browser_fill` | web | `jarvis/automation/browser/tools.py:109` | low → medium | `none` | — | 1 | IMPLEMENTED_NOT_VERIFIED |
| `browser_navigate` | web | `jarvis/automation/browser/tools.py:42` | low → medium | `none` | — | 1 | IMPLEMENTED_NOT_VERIFIED |
| `fetch_url` | web | `jarvis/tools/builtin/web_tools.py:153` | low | `none` | — | 1 | IMPLEMENTED_NOT_VERIFIED |
| `fetch_url_content` | web | `jarvis/plugins/web_browser/__init__.py:28` | low | `none` | — | 0 | IMPLEMENTED_NOT_VERIFIED |
| `get_crypto_price` | web | `jarvis/plugins/market_ticker/__init__.py:27` | low | `none` | — | 0 | IMPLEMENTED_NOT_VERIFIED |
| `get_weather` | web | `jarvis/tools/builtin/utility_tools.py:131` | low | `read_external` | — | 1 | IMPLEMENTED_NOT_VERIFIED |
| `image_search` | web | `jarvis/tools/builtin/web_tools.py:235` | low | `none` | — | 0 | IMPLEMENTED_NOT_VERIFIED |
| `reddit_search` | web | `jarvis/tools/builtin/social_tools.py:90` | low | `none` | — | 0 | IMPLEMENTED_NOT_VERIFIED |
| `twitter_search` | web | `jarvis/tools/builtin/social_tools.py:43` | low | `none` | — | 0 | IMPLEMENTED_NOT_VERIFIED |
| `web_search` | web | `jarvis/tools/builtin/web_tools.py:54` | low | `none` | — | 5 | IMPLEMENTED_NOT_VERIFIED |

See the [baseline report](BASELINE_TEST_REPORT.md) for probe definitions
and the [matrix](FEATURE_TRACEABILITY_MATRIX.md) for repair ownership and
acceptance criteria.

## Follow-up at 4f3ccb3 · domain workflows

The initialized registry and authenticated API still exposed the **same
132 tool names**. A specialist-only factory in
`jarvis/tools/builtin/domain_workflow_tools.py:534-564` adds 20 concrete
implementations. All 20 were declared on agent instances and absent from
the shared tool catalog and observed handoff permissions. The combined
name set has 152 members. Only 132 were enabled in the shared registry.

`jarvis/team/runtime.py:509-520,634-648` resolves permitted names against
the shared registry before passing schemas to the agent. These replace
the agent-local schemas in `jarvis/team/sub_agent.py:212-230`. The
unavailable-tool branch at lines 315–319 rejected a real request to use
`analyze_dataset` through the workflow. Direct execution of the same
implementation returned mean 3. See [D3](BASELINE_TEST_REPORT.md).
The other 19 names share the registration gap. Their workflow executions
were not attempted individually.

| Tool | Class line in domain_workflow_tools.py | Declared by | Shared workflow status |
| --- | ---: | --- | --- |
| `analyze_dataset` | 77 | Data Science Agent | BROKEN |
| `evaluate_classifier` | 106 | Machine Learning Agent | PARTIALLY_IMPLEMENTED |
| `structure_meeting` | 138 | Meeting Agent | PARTIALLY_IMPLEMENTED |
| `build_market_brief` | 160 | Market Research Agent | PARTIALLY_IMPLEMENTED |
| `draft_prd_outline` | 180 | Product Manager Agent | PARTIALLY_IMPLEMENTED |
| `build_project_plan` | 204 | Project Manager Agent | PARTIALLY_IMPLEMENTED |
| `triage_support_ticket` | 240 | Customer Support Agent | PARTIALLY_IMPLEMENTED |
| `qualify_sales_lead` | 269 | Sales Agent | PARTIALLY_IMPLEMENTED |
| `normalize_crm_contact` | 284 | CRM Agent | PARTIALLY_IMPLEMENTED |
| `check_inventory` | 304 | Inventory Agent | PARTIALLY_IMPLEMENTED |
| `prepare_hr_review` | 321 | HR Agent | PARTIALLY_IMPLEMENTED |
| `draft_travel_itinerary` | 340 | Travel Agent | PARTIALLY_IMPLEMENTED |
| `build_wellness_plan` | 360 | Health Agent | PARTIALLY_IMPLEMENTED |
| `outline_legal_research` | 381 | Legal Research Agent | PARTIALLY_IMPLEMENTED |
| `outline_medical_research` | 410 | Medical Research Agent | PARTIALLY_IMPLEMENTED |
| `build_document_outline` | 431 | Documentation Agent | PARTIALLY_IMPLEMENTED |
| `review_writing` | 456 | Writing Agent | PARTIALLY_IMPLEMENTED |
| `build_learning_plan` | 473 | Learning Agent | PARTIALLY_IMPLEMENTED |
| `extract_knowledge_cards` | 493 | Knowledge Agent | PARTIALLY_IMPLEMENTED |
| `prioritize_tasks` | 509 | Productivity Agent | PARTIALLY_IMPLEMENTED |
