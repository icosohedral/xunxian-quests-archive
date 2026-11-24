# 任务数据库 Schema

本 Schema 在 G01 推荐方案获批后建立。`original_data/**` 始终作为只读权威输入，加载阶段的规范化记录保留 `source_file`、`source_row`、`raw_value` 和 `run_id`；发布库只保留来源引用，原始行见下文“来源字段”。

## 来源字段

加载阶段每行以文本形式写入 `source_file` 和 `run_id`，并在 `raw_value`、`raw_values_json` 中保存整行原始值。
加载完成后（`install_views` 之前），`questdb.compact.compact_provenance` 精简数据库：

- 1.0.2 起：`source_file`、`run_id` 换成整数引用（见下表）。
- 1.0.3 起：删除 `raw_value` 和 `raw_values_json`。查看器仍需要的原始列先提成正式字段：
  `quest_target.parent_area_name`、`child_area_name`（原始第 9、10 列，上级地区与子地区），
  `quest.experience_formula`（原始第 76 列，经验公式）；同一任务多个版本之间不同的原始列号
  预先写入 `quest_variant_conflict(quest_id, column_no)`。
- 每行仍保留 `source_file_id` 和 `source_row`，可回到原始文件找到对应行。条件和目标的
  `raw_group_json`（各槽位原值）体积很小，予以保留。

| 表 | 列 | 说明 |
|---|---|---|
| `source_file` | `source_file_id`、`source_file` | 来源文件路径，各数据表通过 `source_file_id` 引用 |
| `load_run` | `load_run_id`、`run_id` | 导入批次，各数据表通过 `load_run_id` 引用 |

`*_detail` 视图和 `quest_full` 仍输出文本形式的 `source_file` 和 `run_id`。直接查询数据表时请连接这两张表，例如：

```sql
SELECT q.quest_id, sf.source_file, q.source_row
FROM quest q
JOIN source_file sf ON sf.source_file_id = q.source_file_id;
```

需要的原始数据文件清单见 `docs/required_source_files.md`。

## 核心原则

- `quest_identity` 保存任务 ID 身份；`quest` 保存一个或多个原始版本。
- `quest` 使用 `(quest_id, version_no)` 复合主键，不静默覆盖重复 ID。
- 任务 `11257` 的两个版本均保存，并设置 `conflict_flag=1`。
- 低置信度字段在加载阶段保存在 `raw_values_json` 中，不强行映射业务语义；发布库不再携带，需要时按来源文件和行号回查原始文件。
- 文本允许缺失、重复或孤立；`source_quest_id` 保存原始 ID，`linked_quest_id` 只在任务存在时填写。
- 物品跨三张来源表保存在 `item_source`，`item` 只保存按明确优先级选出的规范记录。

## 主要表

| 表 | 用途 | 主键 |
|---|---|---|
| `quest_identity` | 唯一任务 ID 及版本数 | `quest_id` |
| `quest` | 任务版本与原始宽行 | `(quest_id, version_no)` |
| `quest_category` | 任务分类 | `category_id` |
| `quest_text` | 任务文本原始行及常用文本列 | `text_row_id` |
| `object_type` | 对象类型和目标表路由 | `object_type_id` |
| `quest_item` | 任务逻辑道具规范记录 | `quest_item_id` |
| `quest_item_source` | 重复任务逻辑道具的全部原始版本 | `quest_item_id + version_no` |
| `quest_event` | 任务事件 | `quest_event_id` |
| `quest_attribute` | 任务属性 | `attribute_id` |
| `quest_camp` | 任务阵营 | `camp_id` |
| `quest_npc` | 任务逻辑 NPC | `quest_npc_id` |
| `quest_target` | 寻路目标 | `target_id` |
| `quest_endpoint` | 接取和提交对象 | 任务版本 + endpoint 类型 |
| `item` | 规范物品记录 | `item_id` |
| `item_source` | 三张物品表的全部来源版本 | `item_id + source_table` |
| `quest_reward` | 固定和通用奖励槽位 | 自增 ID；任务/分组/槽位唯一 |
| `quest_condition` | 条件槽位（后续任务填充） | 自增 ID |
| `quest_objective` | 目标槽位（后续任务填充） | 自增 ID |
| `quest_relation` | 任务关系（后续任务填充） | 自增 ID |
| `quest_precondition_group` | 复杂前置条件原始组 | `group_id` |
| `character` | 实际角色/NPC资源 | `character_id` |
| `character_call_profile` | 动态玩家称谓模板 | `call_profile_id` |
| `character_call_variant` | 称谓模板的玩家类型变体 | `(call_profile_id, variant_no)` |
| `object_mapping` | 实际对象与任务逻辑对象映射 | `mapping_id` |
| `area` / `province` / `scene` | 地理和场景上下文 | 各自 ID |
| `location_context` | 寻路目标到区域的连接 | `target_id` |
| `quest_pool` | 跑环、日常、任务池配置 | `config_id` |
| `special_quest_config` | 特殊任务配置原始行 | `config_id` |
| `quest_feature_config` | 奖励、剧情、快速完成等功能配置 | `config_id` |
| `unresolved_reference` | 缺失标志位等不可解析引用 | `unresolved_id` |
| `external_dependency` | 缺失外部资源清单 | `dependency_id` |
| `load_audit` | 各执行任务加载审计 | `audit_id` |

## 审计与索引

所有业务导入表均保留原始来源字段。任务名称、分类、后续任务、追踪目标、文本任务 ID、对象引用和奖励引用均建立查询索引。SQLite 外键检查在每次自动验收中执行。
