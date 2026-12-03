import './index.css';
import { getModelLogoUrl, getProviderLogoUrl } from '../../assets/providers';
import { GENESIS_LOGO_URL } from '../../genesis/brandConfig';
import { GENESIS_PLATFORM_MODEL_SOURCE } from '../../genesis/models/genesisModelsApi';

/**
 * 模型厂商图标组件
 *
 * 与模型设置页共用同一套确定性分类：没有 vendor_key 的配置显示自定义模型图标；
 * OpenAI 账号显示 OpenAI 图标；明确绑定厂商预设的模型显示 vendor_key 对应的厂商图标；
 * 启元企业模型优先按平台下发的 provider_code / provider_name 匹配对应厂商图标，未匹配时回退启元图标。
 */

export type ModelLike = {
  model_name: string;
  model_provider?: string;
  alias?: string;
  vendor_key?: string;
  source?: string;
  genesis_meta?: {
    provider_code?: string;
    provider_name?: string;
  };
};

const GENESIS_PROVIDER_ICON_ALIASES: ReadonlyArray<readonly [string, readonly string[]]> = [
  ['minimax', ['minimax']],
  ['deepseek', ['deepseek']],
  ['qwen', ['tongyi_qianwen', 'tongyi', 'dashscope', 'qwen', 'alibaba', 'aliyun', '通义', '百炼', '阿里']],
  ['zhipu', ['zhipu', 'bigmodel', 'glm', '智谱']],
  ['doubao', ['volcengine', 'volcano', 'ark', 'doubao', 'bytedance', '火山', '豆包']],
  ['kimi', ['moonshot', 'kimi', '月之暗面']],
  ['openai', ['openai', 'azure_openai', 'azure-openai']],
  ['anthropic', ['anthropic', 'claude']],
  ['google', ['google', 'gemini', 'vertex']],
  ['baidu', ['baidu', 'qianfan', 'ernie', '文心', '千帆', '百度']],
  ['tencent-cloud', ['tencent', 'tencent_cloud', 'hunyuan', '腾讯', '混元']],
  ['baichuan', ['baichuan', '百川']],
  ['01ai', ['01ai', 'lingyiwanwu', '零一']],
  ['mistral', ['mistral']],
  ['groq', ['groq']],
  ['cohere', ['cohere']],
  ['meta', ['meta', 'llama']],
  ['xai', ['xai', 'grok']],
  ['openrouter', ['openrouter']],
  ['perplexity', ['perplexity']],
  ['vllm-omni', ['vllm', 'vllm-omni']],
  ['pangu', ['huawei', 'maas', 'pangu', '华为', '盘古']],
  ['mimo', ['mimo', 'xiaomi', '小米']],
];

/** 按启元平台下发的厂商标识匹配内置厂商图标；未识别时回退启元 Logo。 */
export function getGenesisProviderIconUrl(providerCode?: string, providerName?: string): string {
  const candidates = [providerCode, providerName]
    .map((v) => (v || '').trim().toLowerCase())
    .filter(Boolean);

  for (const candidate of candidates) {
    const direct = getProviderLogoUrl(candidate);
    if (direct) return direct;
    for (const [iconKey, aliases] of GENESIS_PROVIDER_ICON_ALIASES) {
      if (aliases.some((alias) => candidate === alias || candidate.includes(alias))) {
        const matched = getProviderLogoUrl(iconKey);
        if (matched) return matched;
      }
    }
  }
  return GENESIS_LOGO_URL;
}

/** 获取与模型设置页一致的模型图标。 */
export function getProviderIconUrl(model: ModelLike): string {
  if (
    model.source === GENESIS_PLATFORM_MODEL_SOURCE ||
    model.vendor_key === GENESIS_PLATFORM_MODEL_SOURCE ||
    model.vendor_key === 'genesis'
  ) {
    return getGenesisProviderIconUrl(
      model.genesis_meta?.provider_code,
      model.genesis_meta?.provider_name,
    );
  }
  return getModelLogoUrl(model);
}

interface ModelProviderIconProps {
  model: ModelLike;
  className?: string;
}

/** 使用统一模型身份规则渲染对应图标。 */
export function ModelProviderIcon({ model, className }: ModelProviderIconProps) {
  const iconUrl = getProviderIconUrl(model);

  return (
    <img
      className={`model-provider-icon model-provider-icon--img${className ? ` ${className}` : ''}`}
      src={iconUrl}
      alt=""
      aria-hidden="true"
      data-testid="model-provider-icon"
      data-variant="image"
    />
  );
}
