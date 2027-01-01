"""全局测试夹具。

## 配置隔离（v8.4）

``config.json`` 是**用户真实配置**（含 API Key、当前档位）。v8.4 引入「模型档位」
后，``active_lane`` 会改变 ``get_api_key()`` / ``get_base_url_for_key()`` /
``get_selected_models()`` 的返回值——测试若读到用户本地配好的 ``infistar`` 档，
断言就会随「这台机器上用户选了什么档」而飘，甚至把付费档的模型当成免费档期望值。

这里用 autouse 夹具把 ``CONFIG_DIR`` / ``CONFIG_FILE`` 指到 ``tmp_path``，让所有
用例都在**空配置**上跑；需要预置配置的用例自行写入即可。同样打桩 ``key_manager``
的模块级 ``get_api_keys``（它在导入时已绑定旧引用）。

## 工作目录隔离（v8.0）

``core.task_manager`` / ``core.artifacts`` 在**模块导入时**就把
``core.config.get_working_dir`` 绑成了自己的模块级符号，因此测试里对
``core.config.get_working_dir`` 做 monkeypatch **不会生效**——``TaskManager``
落盘时用的仍是旧引用，于是测试数据会写进用户真实工作区
（如 ``~/generated-video``），在任务列表里留下 ``t_ts`` / ``t_diag`` 之类的
脏任务。

这里用 autouse 夹具把这两个模块的符号统一指向 ``tmp_path``：任何用例
（包括忘记自己打桩的用例）都不会再污染真实工作区。
"""

import pytest


@pytest.fixture(autouse=True)
def isolate_working_dir(tmp_path, monkeypatch):
    """把任务落盘目录隔离到当前用例的临时目录。"""
    import core.artifacts as artifacts_mod
    import core.task_manager as task_manager_mod

    target = str(tmp_path)
    monkeypatch.setattr(task_manager_mod, "get_working_dir", lambda: target, raising=False)
    monkeypatch.setattr(artifacts_mod, "get_working_dir", lambda: target, raising=False)
    return target


@pytest.fixture(autouse=True)
def isolate_config(tmp_path, monkeypatch):
    """把 config.json 隔离到当前用例的临时目录（不读、不写用户真实配置）。"""
    import core.config as config_mod

    cfg_dir = tmp_path / "cfg"
    cfg_dir.mkdir(exist_ok=True)
    monkeypatch.setattr(config_mod, "CONFIG_DIR", str(cfg_dir))
    monkeypatch.setattr(config_mod, "CONFIG_FILE", str(cfg_dir / "config.json"))
    # env Key 会让「未配置 Key」的用例失效，统一清掉
    monkeypatch.delenv("AGNES_API_KEY", raising=False)

    from core.api import key_manager as km

    monkeypatch.setattr(km, "get_api_keys", config_mod.get_api_keys, raising=False)
    monkeypatch.setattr(km, "_instance", None, raising=False)
    monkeypatch.setattr(km, "_infistar_instance", None, raising=False)
    monkeypatch.setattr(km, "_infistar_key", "", raising=False)
    monkeypatch.setattr(km, "_lxmone_instance", None, raising=False)
    monkeypatch.setattr(km, "_lxmone_key", "", raising=False)
    yield str(cfg_dir)
    km.reset_key_ring()
