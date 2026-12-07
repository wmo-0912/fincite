import {useEffect, useState} from "react";
import {
  type ModelSettings,
  deleteModelSettings,
  getModelSettings,
  listAvailableModels,
  testModelSettings,
  updateModelSettings,
} from "./api";

type Props = {
  open: boolean;
  initial: ModelSettings | null;
  onClose: () => void;
  onChanged: (settings: ModelSettings) => void;
};

export default function ModelSettingsDialog({
  open,
  initial,
  onClose,
  onChanged,
}: Props) {
  const [apiKey, setApiKey] = useState("");
  const [primaryModel, setPrimaryModel] = useState("qwen3.8-max");
  const [fallbackModel, setFallbackModel] = useState("deepseek-v4.1-flash");
  const [providerName, setProviderName] = useState("OpenAI Compatible");
  const [baseUrl, setBaseUrl] = useState("");
  const [maskedKey, setMaskedKey] = useState<string | null>(null);
  const [models, setModels] = useState<string[]>([]);
  const [manualModels, setManualModels] = useState(false);
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (!initial) return;
    setProviderName(initial.provider_name);
    setBaseUrl(initial.base_url);
    setPrimaryModel(initial.primary_model);
    setFallbackModel(initial.fallback_model);
    setMaskedKey(initial.masked_api_key);
    setApiKey("");
    setModels([]);
    setManualModels(false);
    setMessage("");
  }, [initial, open]);

  if (!open) return null;

  async function save() {
    if (!apiKey.trim()) {
      setMessage("请输入 API Key。");
      return;
    }
    if (!baseUrl.trim()) {
      setMessage("请输入模型平台 Base URL。");
      return;
    }
    setBusy(true);
    try {
      const updated = await updateModelSettings({
        provider_name: providerName.trim() || "OpenAI Compatible",
        base_url: baseUrl.trim(),
        api_key: apiKey.trim(),
        primary_model: primaryModel.trim(),
        fallback_model: fallbackModel.trim(),
      });
      onChanged(updated);
      setMaskedKey(updated.masked_api_key);
      setApiKey("");
      setMessage("配置已加密保存到 MySQL。");
    } catch (reason) {
      setMessage(reason instanceof Error ? reason.message : String(reason));
    } finally {
      setBusy(false);
    }
  }

  async function test() {
    setBusy(true);
    try {
      const result = await testModelSettings(probeInput());
      applyModels(result.models);
      setMessage(
        `${result.message}；主模型${result.primary_available ? "可用" : "不可用"}，` +
          `备用模型${result.fallback_available ? "可用" : "不可用"}`,
      );
    } catch (reason) {
      setMessage(reason instanceof Error ? reason.message : String(reason));
    } finally {
      setBusy(false);
    }
  }

  async function loadModels() {
    setBusy(true);
    try {
      const result = await listAvailableModels(probeInput());
      applyModels(result);
      setMessage(`已读取 ${result.length} 个可用模型。`);
    } catch (reason) {
      setMessage(reason instanceof Error ? reason.message : String(reason));
    } finally {
      setBusy(false);
    }
  }

  async function remove() {
    setBusy(true);
    try {
      await deleteModelSettings();
      const settings = await getModelSettings();
      onChanged(settings);
      setMaskedKey(settings.masked_api_key);
      setMessage("用户模型配置已删除。");
    } catch (reason) {
      setMessage(reason instanceof Error ? reason.message : String(reason));
    } finally {
      setBusy(false);
    }
  }

  function probeInput() {
    return {
      base_url: baseUrl.trim(),
      api_key: apiKey.trim(),
      primary_model: primaryModel.trim(),
      fallback_model: fallbackModel.trim(),
    };
  }

  function applyModels(result: string[]) {
    setModels(result);
    setManualModels(false);
    if (result.length && !result.includes(primaryModel)) {
      setPrimaryModel(result[0]);
    }
    if (result.length && !result.includes(fallbackModel)) {
      setFallbackModel(result[Math.min(1, result.length - 1)]);
    }
  }

  return (
    <div className="settings-backdrop" role="presentation" onMouseDown={onClose}>
      <section
        className="settings-dialog"
        role="dialog"
        aria-modal="true"
        aria-label="模型设置"
        onMouseDown={(event) => event.stopPropagation()}
      >
        <header>
          <div>
            <p className="eyebrow">MODEL CREDENTIALS</p>
            <h2>模型设置</h2>
          </div>
          <button onClick={onClose} aria-label="关闭设置">
            ×
          </button>
        </header>

        <label>
          <span>平台名称</span>
          <input
            value={providerName}
            placeholder="例如：千问平台、公司网关、OpenAI Compatible"
            onChange={(event) => setProviderName(event.target.value)}
          />
        </label>

        <label>
          <span>Base URL</span>
          <input
            value={baseUrl}
            placeholder="https://platform.example.com/v1"
            onChange={(event) => {
              setBaseUrl(event.target.value);
              setModels([]);
              setManualModels(false);
            }}
          />
        </label>

        <label>
          <span>API Key</span>
          <input
            type="password"
            value={apiKey}
            autoComplete="off"
            placeholder={maskedKey ?? "输入你的 API Key"}
            onChange={(event) => {
              setApiKey(event.target.value);
              setModels([]);
              setManualModels(false);
            }}
          />
        </label>

        <div className="settings-model-grid">
          <label>
            <span className="settings-model-label">
              主模型
              <button
                type="button"
                onClick={() => setManualModels((value) => !value)}
              >
                {manualModels ? "列表选择" : "手动输入"}
              </button>
            </span>
            {models.length > 0 && !manualModels ? (
              <select
                value={primaryModel}
                onChange={(event) => setPrimaryModel(event.target.value)}
              >
                {models.map((model) => (
                  <option key={model} value={model}>{model}</option>
                ))}
              </select>
            ) : (
              <input
                value={primaryModel}
                list="available-models"
                placeholder="输入平台返回的模型 ID"
                onChange={(event) => setPrimaryModel(event.target.value)}
              />
            )}
          </label>
          <label>
            <span className="settings-model-label">
              备用模型
              <button
                type="button"
                onClick={() => setManualModels((value) => !value)}
              >
                {manualModels ? "列表选择" : "手动输入"}
              </button>
            </span>
            {models.length > 0 && !manualModels ? (
              <select
                value={fallbackModel}
                onChange={(event) => setFallbackModel(event.target.value)}
              >
                {models.map((model) => (
                  <option key={model} value={model}>{model}</option>
                ))}
              </select>
            ) : (
              <input
                value={fallbackModel}
                list="available-models"
                placeholder="输入平台返回的模型 ID"
                onChange={(event) => setFallbackModel(event.target.value)}
              />
            )}
          </label>
        </div>
        <datalist id="available-models">
          {models.map((model) => <option key={model} value={model} />)}
        </datalist>
        {models.length > 0 ? (
          <p className="settings-model-hint">
            已从平台读取 {models.length} 个模型，可分别选择主模型和备用模型。
          </p>
        ) : null}

        <div className="settings-security-note">
          支持任意 OpenAI 兼容平台。Key 在 MySQL 中仅保存 AES-GCM 密文；
          浏览器不会读取已保存的明文 Key。公网平台必须使用 HTTPS。
        </div>

        {maskedKey ? <p className="settings-masked">当前配置：{maskedKey}</p> : null}
        {message ? <p className="settings-message">{message}</p> : null}

        <footer>
          <button className="danger-button" onClick={() => void remove()} disabled={busy}>
            删除用户配置
          </button>
          <button onClick={() => void loadModels()} disabled={busy}>
            读取模型列表
          </button>
          <button onClick={() => void test()} disabled={busy}>
            测试连接
          </button>
          <button className="primary-button" onClick={() => void save()} disabled={busy}>
            {busy ? "处理中" : "加密保存"}
          </button>
        </footer>
      </section>
    </div>
  );
}
