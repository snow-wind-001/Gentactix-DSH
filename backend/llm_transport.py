"""Per-launch native DSH transport configuration; contains no credentials.

Keep the existing provider route ID so stored DSH sessions remain resumable.
OpenAI-compatible servers must not inherit DeepSeek Messages' effort enum.
"""
import http.client
import json
from urllib.parse import urlsplit


def uses_openai_completions(base_url):
    endpoint = urlsplit(base_url)
    return endpoint.hostname != 'api.deepseek.com' and not endpoint.path.rstrip('/').endswith('/anthropic')


def model_catalog_status(base_url, model, api_key):
    """Read the optional OpenAI-compatible model list without following redirects."""
    connection = None
    limit = 1024 * 1024
    try:
        if not uses_openai_completions(base_url):
            return 'not_applicable'
        endpoint = urlsplit(base_url)
        if endpoint.scheme not in ('http', 'https') or not endpoint.hostname:
            return 'unavailable'
        transport = http.client.HTTPSConnection if endpoint.scheme == 'https' else http.client.HTTPConnection
        connection = transport(endpoint.hostname, endpoint.port, timeout=3)
        connection.request('GET', endpoint.path.rstrip('/') + '/models', headers={
            'Authorization': 'Bearer ' + (api_key or 'EMPTY'), 'Accept': 'application/json',
        })
        response = connection.getresponse()
        if response.status != 200:
            return 'unavailable'
        body = response.read(limit + 1)
        if len(body) > limit:
            return 'unavailable'
        result = json.loads(body)
        if not isinstance(result, dict) or not isinstance(result.get('data'), list):
            return 'unavailable'
        items = result['data']
        if not items or any(not isinstance(item, dict) or not isinstance(item.get('id'), str)
                            or not item['id'] for item in items):
            return 'unavailable'
        if any(item['id'] == model for item in items):
            return 'listed'
        return 'unavailable' if result.get('has_more') else 'not_listed'
    except (ValueError, OSError, http.client.HTTPException):
        return 'unavailable'
    finally:
        if connection is not None:
            connection.close()


def provider_overlay(base_url, model, context_window, max_tokens):
    if not uses_openai_completions(base_url):
        return []
    return [
        {'id': 'llm-deepseek', 'disabled': True},
        {'insert': [{
            'id': 'gentactix-openai-transport',
            'name': '@deepseek-ai/dsh-llm-pi-ai',
            'config': {'providers': {'deepseek-official': {
                'displayName': 'GenTactix OpenAI-compatible',
                'apiKeyEnv': 'DEEPSEEK_API_KEY',
                'api': 'openai-completions',
                'baseURL': base_url,
                'defaultContextWindow': context_window,
                'defaultMaxTokens': max_tokens,
                'compat': {
                    'maxTokensField': 'max_tokens',
                    'supportsStore': False,
                    'supportsDeveloperRole': False,
                    'supportsReasoningEffort': True,
                    'thinkingFormat': 'openai',
                },
                'models': [{
                    'id': model, 'contextWindow': context_window, 'maxTokens': max_tokens,
                    'input': ['text'],
                    'reasoningEfforts': {level: level for level in ('low', 'medium', 'high', 'xhigh')},
                }],
            }}},
        }]},
    ]
