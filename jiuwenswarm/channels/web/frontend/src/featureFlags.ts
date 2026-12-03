/**
 * 前端功能开关（集中管理，便于按构建裁剪 UI）
 */
export const FEATURE_APP_UPDATER_UI = true;

/**
 * 个人上下文（主动上下文）UI 开关。
 * 上下文图谱 + 上下文内容 + 上下文设置三个面板的统一可插拔门控；
 * false 时从侧边栏与主区移除全部个人上下文入口。
 */
export const FEATURE_PERSONAL_CONTEXT_UI = true;

/**
 * 上游华为免费模型活动入口开关。
 * false 时隐藏华为账号免费模型横幅与登录引导，由启元 AI 账号与企业模型入口替代。
 */
export const FEATURE_UPSTREAM_FREE_MODELS = false;
