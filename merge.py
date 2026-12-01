"""
订阅合并脚本 v4：
- 自动从远程拉取原始订阅
- 合并 custom-rules.yaml 自定义分流规则
- 输出完整 Clash 配置
- 保证 GEOIP,CN 在域名规则之后，MATCH 是最终兜底
"""
import yaml
import os
import copy
import requests

SUBSCRIPTION_URLS = [
    'https://gitlab.com/free9999/ipupdate/-/raw/master/backup/img/1/2/ipp/clash.meta2/1/config.yaml',
]
RULES_FILE = 'custom-rules.yaml'
OUTPUT_FILE = os.path.join('docs', os.environ.get('OUTPUT_NAME', 'index.html'))
# 如果远程拉取失败，使用本地 base.yaml 兜底
LOCAL_BASE = 'base.yaml'

def load_yaml(filepath):
    with open(filepath, 'r', encoding='utf-8') as f:
        return yaml.safe_load(f)

def fetch_subscription(url):
    """拉取远程订阅"""
    print(f"拉取订阅: {url}")
    r = requests.get(url, timeout=30, proxies={'http': None, 'https': None})
    r.raise_for_status()
    return yaml.safe_load(r.text)

def merge_config(base, custom_rules):
    config = copy.deepcopy(base)

    proxy_group_name = None
    if config.get('proxy-groups'):
        proxy_group_name = config['proxy-groups'][0]['name']

    if not proxy_group_name:
        raise RuntimeError('base 配置中没有 proxy-groups，无法替换 PROXY 占位符')

    final_rules = []
    for rule in custom_rules:
        if isinstance(rule, str):
            rule = rule.replace(',PROXY,', f',{proxy_group_name},')
            if rule.endswith(',PROXY'):
                rule = rule.replace(',PROXY', f',{proxy_group_name}')
            final_rules.append(rule)
        else:
            final_rules.append(rule)

    # MATCH 是最终兜底；缺失时默认交给第一个策略组。即使规则文件中
    # 存在 MATCH，也将它移动到最后，避免后面的规则永远无法命中。
    match_rules = [
        rule for rule in final_rules
        if str(rule).strip().upper().startswith('MATCH')
    ]
    final_rules = [
        rule for rule in final_rules
        if not str(rule).strip().upper().startswith('MATCH')
    ]
    if match_rules:
        fallback_rule = match_rules[-1]
        if len(match_rules) > 1:
            print(f"  [WARN] 发现 {len(match_rules)} 条 MATCH，仅保留最后一条作为兜底")
    else:
        fallback_rule = f'MATCH,{proxy_group_name}'
        print(f"  [WARN] 自定义规则缺少 MATCH，已自动追加: {fallback_rule}")

    # GEOIP,CN 需要解析 IP；放在域名规则之前可能让被污染的解析结果
    # 提前命中 DIRECT。因此固定放在 MATCH 前。
    geoip_cn_rules = [
        rule for rule in final_rules
        if str(rule).strip().upper().startswith('GEOIP,CN')
    ]
    final_rules = [
        rule for rule in final_rules
        if not str(rule).strip().upper().startswith('GEOIP,CN')
    ]
    if geoip_cn_rules:
        final_rules.extend(geoip_cn_rules)
    final_rules.append(fallback_rule)

    config['rules'] = final_rules
    return config

def main():
    print("=== Clash 订阅合并 ===")
    
    # 依次尝试多个订阅源，全部失败用本地兜底
    base = None
    for url in SUBSCRIPTION_URLS:
        try:
            base = fetch_subscription(url)
            print(f"  远程订阅成功: {url}")
            break
        except Exception as e:
            print(f"  拉取失败: {url} -> {e}")
    if base is None:
        print(f"  使用本地兜底: {LOCAL_BASE}")
        base = load_yaml(LOCAL_BASE)
    
    print(f"  代理: {len(base.get('proxies', []))} 个")
    
    # 同时更新本地 base.yaml
    os.makedirs('.', exist_ok=True)
    with open(LOCAL_BASE, 'w', encoding='utf-8') as f:
        yaml.dump(base, f, allow_unicode=True, default_flow_style=False, sort_keys=False)
    
    # 加载自定义规则
    print(f"加载规则: {RULES_FILE}")
    rules_data = load_yaml(RULES_FILE)
    custom_rules = rules_data.get('rules', [])
    print(f"  自定义规则: {len(custom_rules)} 条")
    
    # 合并
    merged = merge_config(base, custom_rules)
    
    # 输出
    os.makedirs('docs', exist_ok=True)
    with open(OUTPUT_FILE, 'w', encoding='utf-8') as f:
        yaml.dump(merged, f, allow_unicode=True, default_flow_style=False, sort_keys=False)
    
    print(f"\n输出: {OUTPUT_FILE}")
    print(f"  代理: {len(merged.get('proxies', []))} 个")
    print(f"  规则: {len(merged.get('rules', []))} 条")
    print("完成!")

if __name__ == '__main__':
    main()
