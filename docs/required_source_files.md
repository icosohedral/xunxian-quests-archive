# 需要的原始数据文件

数据库不再单独保存原始资源。每行记录都带 `source_file_id` 和 `source_row`：
`source_file_id` 指向 `source_file` 表里的文件路径（相对原始资源目录），
`source_row` 是该文件中的行号。需要查看某行的原貌时，按这两项回到原始文件即可。

## 构建数据库读取的文件

| ID | 文件 |
|---|---|
| 27 | `mb/camp/camp.txt` |
| 3 | `mb/etc/cha_call.txt` |
| 4 | `mb/item/item_list.txt` |
| 5 | `mb/item/item_list2.txt` |
| 6 | `mb/item/item_list3.txt` |
| 2 | `mb/object/cha_list.txt` |
| 37 | `mb/quest/daily_dungeon.txt` |
| 38 | `mb/quest/dshd_guanfu.txt` |
| 39 | `mb/quest/dshd_paohuan.txt` |
| 40 | `mb/quest/dshd_xianpai.txt` |
| 49 | `mb/quest/fate_info.txt` |
| 41 | `mb/quest/hfl_paohuan.txt` |
| 29 | `mb/quest/i_reset_quest.txt` |
| 42 | `mb/quest/msh_guanfu.txt` |
| 43 | `mb/quest/msh_xianpai.txt` |
| 30 | `mb/quest/quest_additional_award.txt` |
| 9 | `mb/quest/quest_atb.txt` |
| 10 | `mb/quest/quest_camp.txt` |
| 31 | `mb/quest/quest_cartoon.txt` |
| 50 | `mb/quest/quest_define.txt` |
| 11 | `mb/quest/quest_event.txt` |
| 28 | `mb/quest/quest_event_ex.txt` |
| 23 | `mb/quest/quest_event_mapping.txt` |
| 32 | `mb/quest/quest_extra_award.txt` |
| 33 | `mb/quest/quest_fastdispatch.txt` |
| 12 | `mb/quest/quest_info.txt` |
| 13 | `mb/quest/quest_item.txt` |
| 36 | `mb/quest/quest_item_ex.txt` |
| 24 | `mb/quest/quest_item_mapping.txt` |
| 45 | `mb/quest/quest_link.txt` |
| 46 | `mb/quest/quest_mutex.txt` |
| 34 | `mb/quest/quest_newlvl_exp.txt` |
| 14 | `mb/quest/quest_npc.txt` |
| 51 | `mb/quest/quest_npc_chat.txt` |
| 25 | `mb/quest/quest_npc_mapping.txt` |
| 15 | `mb/quest/quest_object.txt` |
| 16 | `mb/quest/quest_precondition.txt` |
| 35 | `mb/quest/quest_quick_complete.txt` |
| 47 | `mb/quest/quest_reject.txt` |
| 17 | `mb/quest/quest_sort.txt` |
| 18 | `mb/quest/quest_target.txt` |
| 19 | `mb/quest/quest_text.txt` |
| 44 | `mb/quest/tth_paohuan.txt` |
| 1 | `mb/scn/area_info.txt` |
| 26 | `mb/scn/prov_info.txt` |
| 48 | `mb/scn/scn_info.txt` |

## 合成来源标签

下列取值不是单个文件，而是由多个文件合并、推导得出的记录所用的来源标签：

| ID | 标签 |
|---|---|
| 7 | `mb/item/item_list*.txt` |
| 8 | `mb/quest/*.txt special subset` |
| 20 | `quest_*_mapping.txt` |
| 21 | `quest_info/link/mutex/reject` |
| 22 | `quest_target + scn/*` |

## 查看器运行时直接读取的文件

本地查看器还会在运行时从 `original_data/mb/` 读取以下文件，用于称号、状态名称和地区层级。缺少时对应名称显示为空：

- `mb/etc/title_list.txt`
- `mb/etc/title_group.txt`
- `mb/skill/state_group.txt`
- `mb/scn/prov_info.txt`
