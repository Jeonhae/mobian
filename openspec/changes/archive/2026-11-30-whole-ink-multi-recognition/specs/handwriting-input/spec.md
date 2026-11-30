# Spec Delta

## MODIFIED Requirements

### Requirement: 单字与多字两种输入模式
系统 SHALL 提供单字模式和多字模式；单字模式把整幅画布作为一个字提交，进入候选确认流程，确认后显示一个结果；多字模式把整幅画布笔迹一次提交给本地识别，并按整体文本显示词语结果或单字结果。

#### Scenario: 单字模式提交
- **WHEN** 用户在单字模式下书写一个字并提交
- **THEN** 系统进入候选确认流程，用户确认一个候选后显示该字的一个结果

#### Scenario: 多字模式提交
- **WHEN** 用户在多字模式下书写多个字并提交
- **THEN** 系统把整幅笔迹一次交给 Windows Ink 识别
- **AND** 按整体文本显示词语结果或单字结果

## REMOVED Requirements

### Requirement: 多字笔迹分组
**Reason**: 多字模式改为整幅识别，不再按横向空隙生成逐字组。
**Migration**: 使用整幅 Windows Ink 识别；需要逐字释义时使用“逐字查看”回退。

### Requirement: 多字源图保留
**Reason**: 多字模式不再生成逐字组，因此没有逐字 source PNG。
**Migration**: 逐字查看使用整幅画布作为 source PNG；不再提供按字裁剪图。

### Requirement: 多字内容区域切分（本地）
**Reason**: 多字模式不再做内容区域列投影和切分。
**Migration**: 整幅笔迹一次提交给 Windows Ink；删除切分相关实现和测试。
