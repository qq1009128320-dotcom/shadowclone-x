"""
影分身API - Web UI (Streamlit)
"""
import streamlit as st
import requests
from datetime import datetime
import json

# 配置
API_URL = st.sidebar.text_input("API地址", value="http://localhost:8001")
AGENT_ID = st.sidebar.text_input("Agent ID", value="web-ui-user")

# 初始化session状态
if "token" not in st.session_state:
    st.session_state.token = None
if "client" not in st.session_state:
    st.session_state.client = None


def get_client():
    """获取API客户端"""
    if st.session_state.client is None:
        st.session_state.client = {
            "base_url": API_URL,
            "token": st.session_state.token,
        }
    return st.session_state.client


def login():
    """登录"""
    try:
        response = requests.post(
            f"{API_URL}/api/v1/auth/login",
            json={"agent_id": AGENT_ID, "roles": ["commander"]},
            timeout=10,
        )
        if response.status_code == 200:
            st.session_state.token = response.json()["access_token"]
            st.session_state.client = {
                "base_url": API_URL,
                "token": st.session_state.token,
            }
            st.success("登录成功！")
            st.rerun()
        else:
            st.error(f"登录失败: {response.status_code}")
    except Exception as e:
        st.error(f"连接错误: {e}")


def logout():
    """登出"""
    st.session_state.token = None
    st.session_state.client = None
    st.rerun()


def api_request(endpoint, method="GET", data=None):
    """发送API请求"""
    client = get_client()
    if not client["token"]:
        st.error("请先登录")
        return None
    
    headers = {"Authorization": f"Bearer {client['token']}"}
    try:
        if method == "GET":
            response = requests.get(
                f"{client['base_url']}{endpoint}",
                headers=headers,
                timeout=30,
            )
        elif method == "POST":
            response = requests.post(
                f"{client['base_url']}{endpoint}",
                headers=headers,
                json=data,
                timeout=30,
            )
        elif method == "DELETE":
            response = requests.delete(
                f"{client['base_url']}{endpoint}",
                headers=headers,
                timeout=30,
            )
        
        if response.status_code == 200:
            return response.json()
        else:
            st.error(f"API错误: {response.status_code} - {response.text[:200]}")
            return None
    except Exception as e:
        st.error(f"请求错误: {e}")
        return None


# ============================================================
# 登录页面
# ============================================================
if not st.session_state.token:
    st.title("🔐 影分身记忆系统 - 登录")
    st.write("请输入Agent ID登录")
    
    col1, col2 = st.columns(2)
    with col1:
        st.text_input("Agent ID", value=AGENT_ID, disabled=True)
    with col2:
        st.text_input("API地址", value=API_URL, disabled=True)
    
    if st.button("登录", type="primary", use_container_width=True):
        login()
    
    st.info("""
    ### 快速开始
    
    1. 确保API服务正在运行：`python3 -m uvicorn app.main:app --port 8001`
    2. 输入Agent ID（任意字符串）
    3. 点击登录
    """)
else:
    # ============================================================
    # 主界面
    # ============================================================
    
    # 侧边栏
    with st.sidebar:
        st.title("影分身记忆系统")
        st.caption(f"Agent: {AGENT_ID}")
        
        st.divider()
        
        if st.button("📝 写入记忆", use_container_width=True):
            st.session_state.page = "write"
        if st.button("🔍 搜索记忆", use_container_width=True):
            st.session_state.page = "search"
        if st.button("📊 统计信息", use_container_width=True):
            st.session_state.page = "stats"
        if st.button("👥 Agent管理", use_container_width=True):
            st.session_state.page = "agents"
        if st.button("⚙️ 回流配置", use_container_width=True):
            st.session_state.page = "reflux"
        if st.button("🔌 适配器管理", use_container_width=True):
            st.session_state.page = "adapter"
        if st.button("📈 实时监控", use_container_width=True):
            st.session_state.page = "monitor"
        
        st.divider()
        
        if st.button("🚪 退出登录", use_container_width=True):
            logout()
        
        st.divider()
        st.caption("ShadowClone API v1.0.0")
    
    # 页面路由
    page = st.session_state.get("page", "stats")
    
    if page == "write":
        # 写入记忆页面
        st.title("📝 写入记忆")
        
        with st.form("memory_form"):
            content = st.text_area("记忆内容", height=150, 
                                   placeholder="输入记忆内容...")
            
            col1, col2 = st.columns(2)
            with col1:
                layer = st.selectbox("层级", ["l0", "l1", "l2"])
                domain = st.text_input("领域", value="general")
            with col2:
                namespace = st.text_input("命名空间", value="system")
                source_agent = st.text_input("来源Agent", value=AGENT_ID)
            
            col3, col4 = st.columns(2)
            with col3:
                confidence = st.slider("置信度", 0.0, 1.0, 0.8, 0.05)
            with col4:
                tags = st.text_input("标签（逗号分隔）", placeholder="tag1, tag2")
            
            submitted = st.form_submit_button("💾 写入记忆", type="primary", use_container_width=True)
            
            if submitted and content:
                result = api_request(
                    "/api/v1/memory/",
                    method="POST",
                    data={
                        "content": content,
                        "layer": layer,
                        "domain": domain,
                        "namespace": namespace,
                        "source_agent": source_agent,
                        "confidence": confidence,
                        "tags": [t.strip() for t in tags.split(",")] if tags else [],
                    },
                )
                if result:
                    st.success(f"✅ 写入成功！ID: `{result['id']}`")
                    st.json(result)
    
    elif page == "search":
        # 搜索记忆页面
        st.title("🔍 搜索记忆")
        
        col1, col2 = st.columns([3, 1])
        with col1:
            query = st.text_input("搜索关键词", placeholder="输入搜索词...")
        with col2:
            top_k = st.number_input("返回数量", min_value=1, max_value=50, value=10)
        
        use_vector = st.checkbox("使用向量搜索", value=True)
        
        if st.button("🔎 搜索", type="primary", use_container_width=True):
            if query:
                result = api_request(
                    "/api/v1/memory/search",
                    method="POST",
                    data={
                        "query": query,
                        "top_k": top_k,
                        "use_vector": use_vector,
                    },
                )
                if result:
                    st.subheader(f"找到 {result['total']} 条结果")
                    
                    for i, entry in enumerate(result["results"], 1):
                        with st.expander(
                            f"{i}. {entry['content'][:60]}..." if len(entry['content']) > 60 else f"{i}. {entry['content']}"
                        ):
                            st.json(entry)
            else:
                st.warning("请输入搜索关键词")
    
    elif page == "stats":
        # 统计页面
        st.title("📊 统计信息")
        
        if st.button("🔄 刷新", use_container_width=True):
            st.rerun()
        
        stats = api_request("/api/v1/stats/pool")
        if stats:
            # 指标卡
            col1, col2, col3, col4 = st.columns(4)
            with col1:
                st.metric("总条目数", stats.get("total_entries", 0))
            with col2:
                st.metric("任务记忆", stats.get("total_tasks", 0))
            with col3:
                st.metric("索引大小", stats.get("index_size", 0))
            with col4:
                st.metric("更新時間", stats.get("timestamp", "")[:19])
            
            st.divider()
            
            # 按层级分布
            st.subheader("按层级分布")
            layer_data = stats.get("entries_by_layer", {})
            if layer_data:
                st.bar_chart(layer_data)
            else:
                st.info("暂无数据")
            
            # 按领域分布
            st.subheader("按领域分布")
            domain_data = stats.get("entries_by_domain", {})
            if domain_data:
                st.bar_chart(domain_data)
            else:
                st.info("暂无数据")
            
            st.code(json.dumps(stats, indent=2, ensure_ascii=False), language="json")
    
    elif page == "agents":
        # Agent管理页面
        st.title("👥 Agent管理")
        
        if st.button("🔄 刷新", use_container_width=True):
            st.rerun()
        
        agents = api_request("/api/v1/admin/agents")
        if agents:
            st.subheader(f"已注册 Agent ({len(agents)} 个)")
            
            for agent in agents:
                with st.expander(f"🤖 {agent['agent_id']}"):
                    col1, col2 = st.columns(2)
                    with col1:
                        st.write("**角色:**")
                        st.write(", ".join(agent.get("roles", [])) or "无")
                    with col2:
                        st.write("**领域:**")
                        st.write(", ".join(agent.get("domains", [])) or "无")
                    
                    st.write("**权限:**")
                    for domain, level in agent.get("permissions", {}).items():
                        st.write(f"  - {domain}: {level}")
    
    elif page == "reflux":
        # 回流配置页面
        st.title("⚙️ 回流配置")
        
        # 标签页
        tab1, tab2, tab3 = st.tabs(["策略配置", "回流记录", "手动触发"])
        
        with tab1:
            st.subheader("回流策略")
            
            strategies = api_request("/api/v1/reflux/strategies")
            if strategies:
                for s in strategies:
                    with st.expander(f"📋 {s['name']}"):
                        col1, col2 = st.columns(2)
                        with col1:
                            st.write(f"**源层级:** {s['source_layer']}")
                            st.write(f"**目标层级:** {s['target_layer']}")
                            st.write(f"**置信度阈值:** {s['confidence_threshold']}")
                        with col2:
                            st.write(f"**时间窗口:** {s['time_window_hours']}h" if s['time_window_hours'] else "无")
                            st.write(f"**自动去重:** {'✅' if s['auto_deduplicate'] else '❌'}")
                            st.write(f"**要求主来源:** {'✅' if s['require_primary_source'] else '❌'}")
                        
                        if st.button(f"删除 {s['name']}", key=f"del_{s['name']}", type="secondary"):
                            api_request(f"/api/v1/reflux/strategies/{s['name']}", method="DELETE")
                            st.rerun()
                
                st.divider()
                
                # 创建新策略
                with st.form("new_strategy"):
                    st.write("### 创建新策略")
                    col1, col2 = st.columns(2)
                    with col1:
                        new_name = st.text_input("策略名称")
                        new_source = st.selectbox("源层级", ["l2", "l1"])
                        new_threshold = st.slider("置信度阈值", 0.0, 1.0, 0.7, 0.05)
                    with col2:
                        new_target = st.selectbox("目标层级", ["l1", "l0"])
                        new_window = st.number_input("时间窗口(小时)", min_value=0, value=24)
                        new_dedup = st.checkbox("自动去重", value=True)
                    
                    if st.form_submit_button("➕ 创建策略", use_container_width=True):
                        if new_name:
                            result = api_request(
                                "/api/v1/reflux/strategies",
                                method="POST",
                                data={
                                    "name": new_name,
                                    "source_layer": new_source,
                                    "target_layer": new_target,
                                    "confidence_threshold": new_threshold,
                                    "time_window_hours": new_window if new_window > 0 else None,
                                    "auto_deduplicate": new_dedup,
                                },
                            )
                            if result:
                                st.success("策略创建成功！")
                                st.rerun()
            else:
                st.info("暂无回流策略，请创建")
        
        with tab2:
            st.subheader("回流记录")
            
            status_filter = st.selectbox("状态筛选", ["全部", "pending", "processing", "completed", "failed", "skipped"])
            
            entries = api_request(f"/api/v1/reflux/entries?status_filter={status_filter if status_filter != '全部' else ''}")
            if entries:
                st.write(f"共 {len(entries)} 条记录")
                for e in entries:
                    status_icon = {
                        "pending": "🟡",
                        "processing": "🔵",
                        "completed": "🟢",
                        "failed": "🔴",
                        "skipped": "⚪",
                    }.get(e['status'], "⚪")
                    
                    with st.expander(f"{status_icon} {e['id'][:8]}... [{e['status']}]"):
                        st.write(f"**源记忆:** `{e['source_id']}`")
                        st.write(f"**层级:** {e['source_layer']} → {e['target_layer']}")
                        st.write(f"**内容:** {e['content'][:100]}...")
                        st.write(f"**置信度:** {e['confidence']}")
                        st.write(f"**创建时间:** {e['created_at']}")
                        if e.get('completed_at'):
                            st.write(f"**完成时间:** {e['completed_at']}")
            else:
                st.info("暂无回流记录")
        
        with tab3:
            st.subheader("手动触发回流")
            
            col1, col2 = st.columns(2)
            with col1:
                trigger_strategy = st.selectbox("策略", ["全部", "l2_to_l1_default", "l1_to_l0_default"])
                trigger_source = st.selectbox("源层级", ["全部", "l2", "l1"])
            with col2:
                trigger_target = st.selectbox("目标层级", ["全部", "l1", "l0"])
                dry_run = st.checkbox("干运行（预览）", value=True)
            
            if st.button("🚀 触发回流", type="primary", use_container_width=True):
                data = {
                    "dry_run": dry_run,
                }
                if trigger_strategy != "全部":
                    data["strategy_name"] = trigger_strategy
                if trigger_source != "全部":
                    data["source_layer"] = trigger_source
                if trigger_target != "全部":
                    data["target_layer"] = trigger_target
                
                result = api_request("/api/v1/reflux/trigger", method="POST", data=data)
                if result:
                    st.success(result.get("message", "操作完成"))
                    st.rerun()
    
    elif page == "adapter":
        # 适配器管理页面
        st.title("🔌 适配器管理")
        
        # 刷新按钮
        if st.button("🔄 刷新", use_container_width=True):
            st.rerun()
        
        # 统计概览
        stats = api_request("/api/v1/adapter/adapters/stats")
        if stats:
            col1, col2, col3, col4 = st.columns(4)
            with col1:
                st.metric("总数", stats.get("total", 0))
            with col2:
                st.metric("已连接", stats.get("connected", 0))
            with col3:
                st.metric("未连接", stats.get("disconnected", 0))
            with col4:
                st.metric("错误", stats.get("error", 0))
        
        st.divider()
        
        # 适配器列表
        adapters = api_request("/api/v1/adapter/adapters")
        if adapters:
            for adapter in adapters:
                status_icon = "✅" if adapter['connected'] else "⚪"
                if adapter['status'] == 'error':
                    status_icon = "❌"
                
                with st.expander(f"{status_icon} {adapter['display_name']} ({adapter['status']})"):
                    st.write(f"**平台:** {adapter['platform']}")
                    st.write(f"**名称:** {adapter['name']}")
                    
                    if adapter.get('config'):
                        st.write("**配置:**")
                        for k, v in adapter['config'].items():
                            st.write(f"  - {k}: {v}")
                    
                    col1, col2, col3 = st.columns(3)
                    with col1:
                        if st.button("🔗 连接", key=f"conn_{adapter['name']}", use_container_width=True):
                            api_request(f"/api/v1/adapter/adapters/{adapter['name']}/connect", method="POST")
                            st.rerun()
                    with col2:
                        if st.button("🔌 断开", key=f"disc_{adapter['name']}", use_container_width=True):
                            api_request(f"/api/v1/adapter/adapters/{adapter['name']}/disconnect", method="POST")
                            st.rerun()
                    with col3:
                        if st.button("🧪 测试", key=f"test_{adapter['name']}", use_container_width=True):
                            result = api_request(
                                f"/api/v1/adapter/adapters/{adapter['name']}/test",
                                method="POST",
                                data={"adapter_name": adapter['name']},
                            )
                            if result:
                                if result.get('success'):
                                    st.success(f"测试通过，延迟: {result.get('latency_ms', 'N/A')}ms")
                                else:
                                    st.error(f"测试失败: {result.get('message', '未知错误')}")
        else:
            st.info("暂无适配器")
    
    elif page == "monitor":
        # 实时监控页面
        st.title("📈 实时监控")
        
        # 自动刷新
        auto_refresh = st.checkbox("自动刷新（每5秒）", value=False)
        if auto_refresh:
            st.rerun()
        
        if st.button("🔄 刷新", use_container_width=True):
            st.rerun()
        
        # 仪表盘数据
        dashboard = api_request("/api/v1/monitor/dashboard")
        if dashboard:
            # 记忆池指标
            st.subheader("🧠 记忆池")
            mp = dashboard.get('memory_pool', {})
            col1, col2, col3, col4 = st.columns(4)
            with col1:
                st.metric("总条目", mp.get('total_entries', 0))
            with col2:
                st.metric("任务记忆", mp.get('total_tasks', 0))
            with col3:
                st.metric("索引大小", f"{mp.get('index_size_bytes', 0) // 1024} KB")
            with col4:
                st.metric("领域数", len(mp.get('entries_by_domain', {})))
            
            # 层级分布图
            if mp.get('entries_by_layer'):
                st.bar_chart(mp['entries_by_layer'])
            
            st.divider()
            
            # 性能指标
            st.subheader("⚡ 性能")
            perf = dashboard.get('performance', {})
            col1, col2, col3 = st.columns(3)
            with col1:
                st.metric("平均写入", f"{perf.get('avg_write_latency_ms', 0):.2f} ms")
            with col2:
                st.metric("平均搜索", f"{perf.get('avg_search_latency_ms', 0):.2f} ms")
            with col3:
                st.metric("总操作", perf.get('total_writes', 0) + perf.get('total_searches', 0))
            
            st.divider()
            
            # 回流状态
            st.subheader("🔄 回流状态")
            reflux = dashboard.get('reflux', {})
            col1, col2, col3 = st.columns(3)
            with col1:
                st.metric("待处理", reflux.get('pending', 0), delta_color="inverse")
            with col2:
                st.metric("已完成", reflux.get('completed', 0), delta_color="normal")
            with col3:
                st.metric("失败", reflux.get('failed', 0), delta_color="inverse")
            
            st.divider()
            
            # 原始数据
            with st.expander("📄 原始数据"):
                st.json(dashboard)
        else:
            st.info("暂无监控数据")
