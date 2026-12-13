# Tool inventory

The initialized registry and GET /api/tools agreed on **155 enabled tools** at
8d5c337. There were **29 loaded plugins**. Of these tools, 56 distinct names
appeared in worker declarations and 41 in the measured read-only handoffs.
Other tools can still be reached by plans or direct authorized API calls.
No registered implementation overrides the base Tool.verify method in this snapshot.
Review downstream effects before reporting completion.

The [earlier census](../audits/2026-12-13-c53265b/TOOL_INVENTORY.md) documents
132 names and static usage candidates. The new runtime wires 20 existing domain
tools at brain startup and adds desktop_type_stream, desktop_typing_control and
desktop_drag_drop. tests/test_core_contracts.py:48 proves worker access to analyze_dataset
and checks registration of every domain tool. Desktop Agent declares 11 native tools.
The notification tool uses a separate implementation. open_app and close_app
remain the system tools for application management.

Policy blocks play_music, claude_code, GitHubReviewTool and PublishMarkdownTool
pending replacement of simulated or deferred results. The risk column records the
list API classification without arguments. Policy may still deny a request or
require approval. Cursor and OpenCode coordinate automation and general adapter
changes. Codex owns native controls and gateway enforcement. Copilot owns domain
workflows. Do not delete tools based on these counts alone.

Source is the execute method relative to jarvis/. D records a worker declaration.
H records a handoff permission. A dash means neither. See the
[dispatch test](../../../tests/audit_agent_dispatch.py) for extraction and the
[matrix](FEATURE_TRACEABILITY_MATRIX.md) for independently tested operations.

| Tool | Category | Effective risk | Effect declaration | D/H | Implementation |
| --- | --- | --- | --- | --- | --- |
| DependencyScannerTool | code | low | none | - | plugins/security_scanner/tools.py:60 |
| DockerBuildTool | system | high | none | - | plugins/docker_controller/tools.py:49 |
| DockerRunTool | system | high | none | - | plugins/docker_controller/tools.py:20 |
| DocumentParserTool | file | low | none | H | plugins/document_parser/tools.py:27 |
| GenerateImageTool | research | medium | none | - | plugins/image_generation/tools.py:19 |
| GitHubPRTool | code | high | none | - | plugins/github_integration/tools.py:22 |
| GitHubReviewTool | code | low | none | - | plugins/github_integration/tools.py:55 |
| GraphQueryTool | research | low | none | - | plugins/graph_query/tools.py:30 |
| JupyterExecutionTool | code | prohibited | code_exec | - | plugins/jupyter_kernel/tools.py:28 |
| NetworkScannerTool | system | high | read_external | - | plugins/network_scanner/tools.py:46 |
| PublishMarkdownTool | file | high | none | - | plugins/markdown_publisher/tools.py:20 |
| SQLQueryTool | system | high | none | D | plugins/sql_connector/tools.py:19 |
| SecretsDetectorTool | code | low | none | - | plugins/security_scanner/tools.py:76 |
| StaticAnalysisTool | code | low | none | - | plugins/security_scanner/tools.py:29 |
| VectorSearchTool | research | low | none | - | plugins/vector_memory/tools.py:25 |
| WebScraperTool | research | low | none | - | plugins/web_scraper/tools.py:18 |
| WebSearchTool | research | low | none | - | plugins/web_search/tools.py:17 |
| analyze_csv | analytics | low | none | H | tools/builtin/workflow_tools.py:48 |
| analyze_dataset | analytics | low | none | DH | tools/builtin/domain_workflow_tools.py:61 |
| analyze_screen | desktop | medium | none | - | vision/vision_tools.py:106 |
| browser_click | web | medium | none | - | automation/browser/tools.py:73 |
| browser_extract | web | medium | none | - | automation/browser/tools.py:144 |
| browser_fill | web | medium | none | - | automation/browser/tools.py:109 |
| browser_navigate | web | medium | none | - | automation/browser/tools.py:42 |
| build_document_outline | custom | low | none | DH | tools/builtin/domain_workflow_tools.py:61 |
| build_learning_plan | custom | low | none | DH | tools/builtin/domain_workflow_tools.py:61 |
| build_market_brief | research | low | none | DH | tools/builtin/domain_workflow_tools.py:61 |
| build_project_plan | custom | low | none | DH | tools/builtin/domain_workflow_tools.py:61 |
| build_wellness_plan | custom | low | none | DH | tools/builtin/domain_workflow_tools.py:61 |
| calculator | analytics | low | none | DH | tools/builtin/utility_tools.py:91 |
| calendar_check_availability | custom | low | none | - | plugins/google_calendar/tools.py:379 |
| calendar_create_event | custom | medium | none | - | plugins/google_calendar/tools.py:196 |
| calendar_delete_event | custom | high | none | - | plugins/google_calendar/tools.py:336 |
| calendar_get_agenda | custom | low | none | - | plugins/google_calendar/tools.py:477 |
| calendar_get_event | custom | low | none | H | plugins/google_calendar/tools.py:147 |
| calendar_list_calendars | custom | low | none | - | plugins/google_calendar/tools.py:437 |
| calendar_list_events | custom | low | none | H | plugins/google_calendar/tools.py:88 |
| calendar_update_event | custom | medium | none | - | plugins/google_calendar/tools.py:271 |
| check_inventory | business | low | none | DH | tools/builtin/domain_workflow_tools.py:61 |
| check_system_health | system | low | none | DH | tools/builtin/system_tools.py:59 |
| claude_code | system | high | none | D | tools/builtin/system_tools.py:1515 |
| close_app | system | high | none | D | tools/builtin/system_tools.py:595 |
| contacts_get_details | communication | low | none | - | plugins/google_contacts/tools.py:105 |
| contacts_list_all | communication | low | none | - | plugins/google_contacts/tools.py:144 |
| contacts_search | communication | low | none | - | plugins/google_contacts/tools.py:59 |
| customer_orders | support | low | none | H | tools/builtin/workflow_tools.py:20 |
| daily_briefing | custom | low | none | - | plugins/google_briefing/tools.py:45 |
| desktop_drag_drop | desktop | medium | device_control | D | automation/desktop/tools.py:545 |
| desktop_keyboard_hotkey | desktop | medium | device_control | D | automation/desktop/tools.py:313 |
| desktop_keyboard_type | desktop | medium | device_control | D | automation/desktop/tools.py:266 |
| desktop_mouse_click | desktop | medium | device_control | D | automation/desktop/tools.py:169 |
| desktop_mouse_move | desktop | medium | device_control | D | automation/desktop/tools.py:120 |
| desktop_screen_capture | desktop | medium | read_local | D | automation/desktop/tools.py:498 |
| desktop_scroll | desktop | medium | device_control | D | automation/desktop/tools.py:204 |
| desktop_show_notification | system | medium | none | D | tools/builtin/system_tools.py:1641 |
| desktop_type_stream | desktop | medium | device_control | D | automation/desktop/tools.py:582 |
| desktop_typing_control | desktop | medium | device_control | D | automation/desktop/tools.py:630 |
| desktop_uia_inspect | desktop | low | none | DH | automation/desktop/tools.py:451 |
| desktop_window_manager | desktop | medium | device_control | D | automation/desktop/tools.py:383 |
| docs_append | file | medium | none | - | plugins/google_docs/tools.py:177 |
| docs_create | file | medium | none | - | plugins/google_docs/tools.py:115 |
| docs_read | file | low | none | - | plugins/google_docs/tools.py:71 |
| docs_search | file | low | none | - | plugins/google_docs/tools.py:242 |
| draft_prd_outline | custom | low | none | DH | tools/builtin/domain_workflow_tools.py:61 |
| draft_travel_itinerary | business | low | none | DH | tools/builtin/domain_workflow_tools.py:61 |
| drive_create_folder | file | medium | none | - | plugins/google_drive/tools.py:302 |
| drive_get_file_info | file | low | none | - | plugins/google_drive/tools.py:460 |
| drive_list_recent | file | low | none | - | plugins/google_drive/tools.py:408 |
| drive_read_file | file | low | none | - | plugins/google_drive/tools.py:137 |
| drive_search_files | file | low | none | - | plugins/google_drive/tools.py:79 |
| drive_share_file | file | high | none | - | plugins/google_drive/tools.py:357 |
| drive_upload_file | file | medium | none | - | plugins/google_drive/tools.py:222 |
| evaluate_classifier | analytics | low | none | DH | tools/builtin/domain_workflow_tools.py:61 |
| extract_knowledge_cards | custom | low | none | DH | tools/builtin/domain_workflow_tools.py:61 |
| fetch_url | web | low | none | DH | tools/builtin/web_tools.py:153 |
| fetch_url_content | web | low | none | - | plugins/web_browser/__init__.py:28 |
| find_element | desktop | low | none | - | vision/vision_tools.py:145 |
| get_crypto_price | web | low | none | - | plugins/market_ticker/__init__.py:27 |
| get_datetime | system | low | none | DH | tools/builtin/system_tools.py:1597 |
| get_system_stats | system | low | none | - | plugins/system_controller/__init__.py:22 |
| get_weather | web | low | read_external | DH | tools/builtin/utility_tools.py:131 |
| gmail_draft_message | communication | medium | none | - | plugins/google_gmail/tools.py:348 |
| gmail_get_labels | communication | low | none | - | plugins/google_gmail/tools.py:455 |
| gmail_get_unread_count | communication | low | none | - | plugins/google_gmail/tools.py:559 |
| gmail_list_messages | communication | low | none | - | plugins/google_gmail/tools.py:115 |
| gmail_modify_labels | communication | medium | none | - | plugins/google_gmail/tools.py:503 |
| gmail_read_message | communication | low | none | - | plugins/google_gmail/tools.py:221 |
| gmail_reply_to_message | communication | high | none | - | plugins/google_gmail/tools.py:403 |
| gmail_send_message | communication | high | none | - | plugins/google_gmail/tools.py:290 |
| google_search_all | custom | low | none | - | plugins/google_search_all/tools.py:41 |
| graph_add_project | memory | low | none | - | tools/builtin/graph_tools.py:278 |
| graph_build | memory | high | none | - | tools/builtin/graph_tools.py:229 |
| graph_explain | memory | low | none | - | tools/builtin/graph_tools.py:116 |
| graph_path | memory | low | none | - | tools/builtin/graph_tools.py:174 |
| graph_query | memory | low | none | - | tools/builtin/graph_tools.py:62 |
| image_search | web | low | none | DH | tools/builtin/web_tools.py:235 |
| list_directory | file | low | none | DH | plugins/file_manager/__init__.py:96 |
| list_files | file | low | none | DH | tools/builtin/system_tools.py:1094 |
| market_analysis | research | low | none | DH | tools/builtin/market_tools.py:211 |
| meeting_prep | custom | low | none | - | plugins/google_briefing/tools.py:128 |
| mobile_get_battery | system | low | none | - | tools/builtin/mobile_tools.py:229 |
| mobile_get_location | system | low | none | - | tools/builtin/mobile_tools.py:196 |
| mobile_make_call | communication | high | none | - | tools/builtin/mobile_tools.py:320 |
| mobile_read_screen | system | low | none | - | tools/builtin/mobile_tools.py:163 |
| mobile_scroll | system | medium | none | - | tools/builtin/mobile_tools.py:126 |
| mobile_send_sms | communication | high | none | - | tools/builtin/mobile_tools.py:275 |
| mobile_show_notification | system | medium | none | - | tools/builtin/mobile_tools.py:370 |
| mobile_tap | system | medium | none | - | tools/builtin/mobile_tools.py:35 |
| mobile_type | system | medium | none | - | tools/builtin/mobile_tools.py:81 |
| n8n_workflows | system | medium | none | - | tools/builtin/n8n_tools.py:57 |
| normalize_crm_contact | business | low | none | DH | tools/builtin/domain_workflow_tools.py:61 |
| open_app | system | medium | none | D | tools/builtin/system_tools.py:390 |
| outline_legal_research | research | low | none | DH | tools/builtin/domain_workflow_tools.py:61 |
| outline_medical_research | research | low | none | DH | tools/builtin/domain_workflow_tools.py:61 |
| play_music | system | medium | none | D | tools/builtin/system_tools.py:1325 |
| prepare_hr_review | business | low | none | DH | tools/builtin/domain_workflow_tools.py:61 |
| press_key | system | medium | none | D | tools/builtin/system_tools.py:950 |
| prioritize_tasks | custom | low | none | DH | tools/builtin/domain_workflow_tools.py:61 |
| qualify_sales_lead | business | low | none | DH | tools/builtin/domain_workflow_tools.py:61 |
| read_file | file | low | none | DH | plugins/file_manager/__init__.py:29 |
| read_obsidian_note | file | medium | write_local | - | tools/builtin/obsidian_tools.py:103 |
| read_screen_error | desktop | low | none | - | vision/vision_tools.py:178 |
| reddit_search | web | low | none | - | tools/builtin/social_tools.py:90 |
| review_writing | custom | low | none | DH | tools/builtin/domain_workflow_tools.py:61 |
| run_command | system | high | none | D | tools/builtin/system_tools.py:1015 |
| schedule_reminder | custom | medium | write_local | - | tools/builtin/workflow_tools.py:75 |
| search_files | file | low | none | DH | tools/builtin/system_tools.py:1271 |
| sheets_append_row | custom | medium | none | - | plugins/google_sheets/tools.py:247 |
| sheets_create | custom | medium | none | - | plugins/google_sheets/tools.py:149 |
| sheets_list_sheets | custom | low | none | - | plugins/google_sheets/tools.py:198 |
| sheets_read_range | custom | low | none | - | plugins/google_sheets/tools.py:42 |
| sheets_write_range | custom | medium | none | - | plugins/google_sheets/tools.py:97 |
| stage_skill_for_review | system | high | none | D | tools/builtin/system_tools.py:1364 |
| structure_meeting | custom | low | none | DH | tools/builtin/domain_workflow_tools.py:61 |
| sync_obsidian_note | file | medium | write_local | - | tools/builtin/obsidian_tools.py:53 |
| system_info | system | low | none | DH | tools/builtin/system_tools.py:80 |
| take_screenshot | desktop | medium | none | - | vision/vision_tools.py:50 |
| tasks_create_task | custom | medium | none | - | plugins/task_calendar/tools.py:128 |
| tasks_delete_task | custom | high | none | - | plugins/task_calendar/tools.py:236 |
| tasks_get_tasks | custom | low | none | - | plugins/task_calendar/tools.py:77 |
| tasks_list_tasklists | custom | low | none | - | plugins/task_calendar/tools.py:37 |
| tasks_update_task | custom | medium | none | - | plugins/task_calendar/tools.py:178 |
| telegram_send_message | communication | medium | none | - | plugins/messenger_bridge/tools.py:115 |
| test_internal_apis | system | low | none | DH | tools/builtin/system_tools.py:1536 |
| triage_support_ticket | support | low | none | DH | tools/builtin/domain_workflow_tools.py:61 |
| twitter_search | web | low | none | - | tools/builtin/social_tools.py:43 |
| unit_converter | analytics | low | none | DH | tools/builtin/utility_tools.py:201 |
| v_nexus_api_call | custom | low | none | - | plugins/v_nexus/plugin.py:116 |
| web_search | web | low | none | DH | tools/builtin/web_tools.py:54 |
| whatsapp_send_message | communication | medium | none | - | plugins/messenger_bridge/tools.py:48 |
| write_file | file | high | write_local | D | plugins/file_manager/__init__.py:63 |
| youtube_get_transcript | research | low | none | - | plugins/google_youtube/tools.py:202 |
| youtube_get_video_info | research | low | none | - | plugins/google_youtube/tools.py:136 |
| youtube_list_playlists | research | low | none | - | plugins/google_youtube/tools.py:259 |
| youtube_search | research | low | none | - | plugins/google_youtube/tools.py:70 |
