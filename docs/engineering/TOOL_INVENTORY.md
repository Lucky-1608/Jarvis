# Tool inventory

The initialized Windows registry exposed 132 enabled names in 11 categories.
`test_inventory_matches_runtime` checks that authenticated `GET /api/tools`
matches `brain.tools.list_names()`. The following snapshot uses the default
checkout without user-installed tools.

## Risk

`risk_level` comes from metadata. The API derives `effective_risk_level`
by evaluating an empty argument dictionary. These values differ for
35 tools. The executor evaluates the actual validated parameters on each call.

| Risk | Declared | Empty arguments |
| --- | ---: | ---: |
| low | 97 | 71 |
| medium | 9 | 41 |
| high | 25 | 19 |
| prohibited | 1 | 1 |

## Enabled names by declared risk

| Category | Risk | Count | Tool names |
| --- | --- | ---: | --- |
| analytics | low | 3 | `analyze_csv`, `calculator`, `unit_converter` |
| code | low | 4 | `DependencyScannerTool`, `GitHubReviewTool`, `SecretsDetectorTool`, `StaticAnalysisTool` |
| code | high | 1 | `GitHubPRTool` |
| code | prohibited | 1 | `JupyterExecutionTool` |
| communication | low | 11 | `contacts_get_details`, `contacts_list_all`, `contacts_search`, `gmail_draft_message`, `gmail_get_labels`, `gmail_get_unread_count`, `gmail_list_messages`, `gmail_modify_labels`, `gmail_read_message`, `telegram_send_message`, `whatsapp_send_message` |
| communication | high | 4 | `gmail_reply_to_message`, `gmail_send_message`, `mobile_make_call`, `mobile_send_sms` |
| custom | low | 16 | `calendar_check_availability`, `calendar_get_agenda`, `calendar_get_event`, `calendar_list_calendars`, `calendar_list_events`, `daily_briefing`, `google_search_all`, `meeting_prep`, `schedule_reminder`, `sheets_create`, `sheets_list_sheets`, `sheets_read_range`, `tasks_create_task`, `tasks_get_tasks`, `tasks_list_tasklists`, `tasks_update_task` |
| custom | high | 7 | `calendar_create_event`, `calendar_delete_event`, `calendar_update_event`, `sheets_append_row`, `sheets_write_range`, `tasks_delete_task`, `v_nexus_api_call` |
| desktop | low | 5 | `analyze_screen`, `desktop_uia_inspect`, `find_element`, `read_screen_error`, `take_screenshot` |
| desktop | medium | 7 | `desktop_keyboard_hotkey`, `desktop_keyboard_type`, `desktop_mouse_click`, `desktop_mouse_move`, `desktop_screen_capture`, `desktop_scroll`, `desktop_window_manager` |
| file | low | 13 | `DocumentParserTool`, `PublishMarkdownTool`, `docs_read`, `docs_search`, `drive_create_folder`, `drive_get_file_info`, `drive_list_recent`, `drive_read_file`, `drive_search_files`, `list_directory`, `list_files`, `read_file`, `search_files` |
| file | medium | 2 | `read_obsidian_note`, `sync_obsidian_note` |
| file | high | 5 | `docs_append`, `docs_create`, `drive_share_file`, `drive_upload_file`, `write_file` |
| memory | low | 4 | `graph_add_project`, `graph_explain`, `graph_path`, `graph_query` |
| memory | high | 1 | `graph_build` |
| research | low | 10 | `GenerateImageTool`, `GraphQueryTool`, `VectorSearchTool`, `WebScraperTool`, `WebSearchTool`, `market_analysis`, `youtube_get_transcript`, `youtube_get_video_info`, `youtube_list_playlists`, `youtube_search` |
| support | low | 1 | `customer_orders` |
| system | low | 18 | `check_system_health`, `claude_code`, `desktop_show_notification`, `get_datetime`, `get_system_stats`, `mobile_get_battery`, `mobile_get_location`, `mobile_read_screen`, `mobile_scroll`, `mobile_show_notification`, `mobile_tap`, `mobile_type`, `n8n_workflows`, `open_app`, `play_music`, `press_key`, `system_info`, `test_internal_apis` |
| system | high | 7 | `DockerBuildTool`, `DockerRunTool`, `NetworkScannerTool`, `SQLQueryTool`, `close_app`, `run_command`, `stage_skill_for_review` |
| web | low | 12 | `browser_click`, `browser_extract`, `browser_fill`, `browser_navigate`, `fetch_url`, `fetch_url_content`, `get_crypto_price`, `get_weather`, `image_search`, `reddit_search`, `twitter_search`, `web_search` |

## Execution evidence and conflicts

- `write_file` was exercised through the HTTP approval flow in a temporary
  workspace. The test read back the file and matched the event to the stored
  execution row and receipt. See [API contracts](API_CONTRACTS.md).
- Startup logged `tool_registry.override` for `read_file` and `write_file`
  (system tools then file manager) and `youtube_search` (social tools then
  Google YouTube). The registry keeps one value per name. Preserve the
  accepted parameters and permissions when reconciling these implementations.
- `v_nexus_api_call` declares high risk. Policy rates GET low and writes high.
  A configured connector alone gives no evidence of access to a real account.
- `GitHubReviewTool` returns a deferred message. Treat review submission as
  NOT_IMPLEMENTED. The presence of `JupyterExecutionTool` confers no authority
  to execute code.
- For other names, use the [matrix](FEATURE_TRACEABILITY_MATRIX.md) to identify
  tested paths. The inventory itself covers discovery only.
