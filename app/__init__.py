"""变奏鸣钟编排工具 (change-ringing composition tool).

模块划分:
- ringing: 排列与 place notation 基础运算
- methods: 方法表 (Plain Bob Doubles/Minor/Triples)
- proof: 真伪证明 (truth proof)
- music: 结尾音组合 (music / ending) 偏好
- search: 叫法自动搜索 (DFS + 剪枝 + 近邻候选)
- server: 标准库 http.server 实现的 JSON API
"""
