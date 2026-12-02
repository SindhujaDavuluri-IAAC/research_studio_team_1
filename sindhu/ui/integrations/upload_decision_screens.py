"""Upload reviewed local decision screens to the existing private Stitch project."""
import base64
import json
from pathlib import Path
from urllib.request import Request, urlopen

from .stitch import CONFIG, ROOT, Stitch
from .upload_reference import returned_screens, unpack


def main():
    config = json.loads(CONFIG.read_text(encoding='utf-8'))
    resource = config['project_resource']
    client = Stitch()
    project = unpack(client.call('tools/call', {'name': 'get_project', 'arguments': {'name': resource}}))
    if project.get('name') != resource or project.get('visibility') != 'PRIVATE':
        raise ValueError('Expected private Stitch project not verified.')
    names = ['property', 'roof', 'solar', 'demand', 'sharing', 'investment', 'decision', 'impact']
    existing = unpack(client.call('tools/call', {'name': 'list_screens',
        'arguments': {'projectId': resource.split('/')[-1]}})).get('screens', [])
    titles = {screen.get('title') for screen in existing}
    if any(f'REVIEWED TEMPLATE — {name.title()}' in titles for name in names):
        raise ValueError('Reviewed screens already exist; update them individually instead of duplicating them.')
    requests = []
    for name in names:
        content = (ROOT / 'ui/stitch/screens' / (name + '.html')).read_bytes()
        requests.append({'screen': {'title': f'REVIEWED TEMPLATE — {name.title()}',
            'htmlCode': {'fileContentBase64': base64.b64encode(content).decode(), 'mimeType': 'text/html'},
            'screenType': 'DOCUMENT', 'isCreatedByClient': True, 'generatedBy': 'UserUploadedHtml'}})
    payload = {'parent': resource, 'requests': requests, 'createScreenInstances': True}
    request = Request(f'https://stitch.googleapis.com/v1/{resource}/screens:batchCreate',
        data=json.dumps(payload).encode(), method='POST',
        headers={'Content-Type': 'application/json', 'X-Goog-Api-Key': client.headers['X-Goog-Api-Key']})
    with urlopen(request, timeout=120) as response:
        result = json.load(response)
    screens = returned_screens(result)
    print(json.dumps([{'name': item.get('name'), 'title': item.get('title')} for item in screens]))


if __name__ == '__main__':
    main()
