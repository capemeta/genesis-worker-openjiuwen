import i18n from 'i18next';
import { initReactI18next } from 'react-i18next';
import LanguageDetector from 'i18next-browser-languagedetector';
import zh from './locales/zh.json';
import en from './locales/en.json';
import genesisZh from './overrides/genesis.zh.json';
import genesisEn from './overrides/genesis.en.json';

function mergeLocaleOverrides(
  base: Record<string, unknown>,
  override: Record<string, unknown>,
): Record<string, unknown> {
  const result: Record<string, unknown> = { ...base };
  for (const [key, value] of Object.entries(override)) {
    const existing = result[key];
    if (
      value &&
      typeof value === 'object' &&
      !Array.isArray(value) &&
      existing &&
      typeof existing === 'object' &&
      !Array.isArray(existing)
    ) {
      result[key] = mergeLocaleOverrides(
        existing as Record<string, unknown>,
        value as Record<string, unknown>,
      );
    } else {
      result[key] = value;
    }
  }
  return result;
}

const resources = {
  zh: { translation: mergeLocaleOverrides(zh, genesisZh) },
  en: { translation: mergeLocaleOverrides(en, genesisEn) },
};

i18n
  .use(LanguageDetector)
  .use(initReactI18next)
  .init({
    resources,
    fallbackLng: 'zh',
    supportedLngs: ['zh', 'en'],
    interpolation: {
      escapeValue: false,
    },
    detection: {
      // 未手动选择过语言时默认中文（与后端 preferred_language 默认值一致），
      // 不再跟随 navigator（桌面 WebView2 常为 en-US，导致启动初期显示英文）。
      order: ['localStorage'],
      caches: ['localStorage'],
    },
  });

function syncDocumentBrandTitle() {
  if (typeof document === 'undefined') return;
  const localizedTitle = i18n.t('genesis.appTitle');
  if (localizedTitle && localizedTitle !== 'genesis.appTitle') {
    document.title = localizedTitle;
  }
}

syncDocumentBrandTitle();
i18n.on('languageChanged', syncDocumentBrandTitle);

export default i18n;
