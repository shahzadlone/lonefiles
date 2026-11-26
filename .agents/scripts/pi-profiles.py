"""Merge the portable dotfile fragments into Pi/Pi-Bolt and Oh My Pi."""
import copy
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess

import yaml


def read_mapping(path):
    if path.is_symlink() or path.parent.resolve() != path.parent:
        raise ValueError('Unsafe native profile path')
    if not path.exists():
        return None, {}
    info = path.stat()
    if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o022:
        raise ValueError('Unsafe native profile file')
    before = path.read_bytes()
    try:
        data = json.loads(before) if path.suffix == '.json' else yaml.safe_load(before)
    except yaml.YAMLError:
        # Parser diagnostics can quote the private configuration line.
        raise ValueError('Invalid native YAML') from None
    if data is None:
        data = {}
    if not isinstance(data, dict):
        raise ValueError('Expected a mapping')
    return before, data


def merge_package(packages, item):
    # Pi accepts both source strings and objects with resource filters.
    matches = [
        i for i, entry in enumerate(packages)
        if (entry.get('source') if isinstance(entry, dict) else entry) == item['source']
    ]
    if not matches:
        packages.append(item)
        return
    filters = {}
    for i in matches:
        if isinstance(packages[i], dict):
            filters.update(packages[i])
    packages[matches[0]] = {**filters, **item}
    for i in reversed(matches[1:]):
        del packages[i]


def merge(dest, fragment):
    for key, value in fragment.items():
        if isinstance(value, dict):
            merge(dest.setdefault(key, {}), value)
        elif isinstance(value, list):
            existing = dest.setdefault(key, [])
            for item in value:
                if key == 'packages' and isinstance(item, dict) and 'source' in item:
                    merge_package(existing, item)
                elif item not in existing:
                    existing.append(item)
        else:
            dest[key] = value


def yaml_path(directory, stem):
    for suffix in ('.yml', '.yaml'):
        candidate = directory / (stem + suffix)
        if candidate.exists():
            return candidate
    if any((directory / (stem + s)).exists() for s in ('.json', '.jsonc')):
        raise ValueError('Open OMP once to migrate legacy native files before applying')
    return directory / (stem + '.yml')


def configure(root, client_providers, verified, policy, replace):
    target = policy['compact_at_tokens']
    model = verified['model']
    route = 'source-llm/' + model
    for name, command, directory in [('pi', 'pi', Path.home() / '.pi/agent'),
                                      ('oh-my-pi', 'omp', Path.home() / '.omp/agent')]:
        executable = shutil.which(command)
        if not executable:
            continue
        if directory.resolve() != directory:
            raise ValueError('Linked native profile directory')
        directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        is_pi = name == 'pi'
        provider = client_providers.get(name)
        settings_path = directory / 'settings.json' if is_pi else yaml_path(directory, 'config')
        models_path = directory / 'models.json' if is_pi else yaml_path(directory, 'models')
        original_models, models = read_mapping(models_path)
        original_settings, settings = read_mapping(settings_path)
        before_models, before_settings = copy.deepcopy(models), copy.deepcopy(settings)
        providers = models.setdefault('providers', {})
        previous = providers.get('source-llm', {})
        old_routes = {'source-llm/' + m['id'] for m in previous.get('models', [])}
        retired = old_routes - ({route} if provider else set())
        if provider:
            providers['source-llm'] = provider if is_pi else dict(provider, authHeader=True)
        else:
            providers.pop('source-llm', None)
        fragment_name = 'settings.json' if is_pi else 'config.yml'
        _, fragment = read_mapping(root / 'harnesses' / name / fragment_name)
        merge(settings, fragment)
        compaction = settings['compaction']
        if is_pi:
            result = subprocess.run(['node', str(root / 'harnesses/pi/model-windows.mjs'),
                                     executable, *providers], check=True, capture_output=True)
            windows = json.loads(result.stdout)
            overrides = compaction.setdefault('modelOverrides', {})
            for selector, window in windows.items():
                if window > target or selector in overrides:
                    base_reserve = compaction.get('reserveTokens', 16384)
                    overrides.setdefault(selector, {})['reserveTokens'] = max(base_reserve, window - target)
            for obsolete in retired:
                overrides.pop(obsolete, None)
            if provider:
                overrides.setdefault(route, {})['reserveTokens'] = verified['window'] - verified['compact_at']
                if 'defaultProvider' not in settings or (settings.get('defaultProvider') == 'source-llm'
                        and 'source-llm/' + settings.get('defaultModel', '') in old_routes):
                    settings.update(defaultProvider='source-llm', defaultModel=model)
            elif settings.get('defaultProvider') == 'source-llm':
                settings.pop('defaultProvider')
                settings.pop('defaultModel', None)
        else:
            compaction['thresholdTokens'] = target
            thresholds = compaction.setdefault('modelThresholds', {})
            for obsolete in retired:
                thresholds.pop(obsolete, None)
            roles = settings.setdefault('modelRoles', {})
            old_default = roles.get('default')
            if provider:
                thresholds[route] = 'f' + str(verified['compact_at'])
                if 'default' not in roles or (isinstance(old_default, str) and old_default in old_routes):
                    roles['default'] = route
            elif isinstance(old_default, str) and old_default in retired:
                roles.pop('default')
        # A real user may sign in or save a preference while sync runs.
        for path, original, before, after in [(models_path, original_models, before_models, models),
                                               (settings_path, original_settings, before_settings, settings)]:
            if before == after:
                continue
            if read_mapping(path)[0] != original:
                raise ValueError('Native configuration changed during sync. Retry.')
            data = json.dumps(after, indent=2) + '\n' if is_pi else yaml.safe_dump(after, sort_keys=False)
            replace(path, data.encode())
        entry = directory / 'AGENTS.md'
        if not os.path.lexists(entry):
            entry.symlink_to(os.path.relpath(root / 'AGENTS.md', directory))
        print(f'{name}: applied {settings_path.name} and {models_path.name}')
