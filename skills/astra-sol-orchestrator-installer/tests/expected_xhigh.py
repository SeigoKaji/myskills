"""Independent expected migration from the historical releases to GPT-6.3 Astra."""
OLD_SOL = ('sol_max_worker', 'sol_max_verifier', 'sol_max_implementation_specialist', 'sol_max_design_specialist')
ASTRA_XHIGH = tuple(n.replace('sol_max_', 'astra_xhigh_') for n in OLD_SOL)


def current_name(old):
    return old.replace('sol_max_', 'astra_xhigh_').replace('sol_xhigh_', 'astra_xhigh_')


def assert_role_upgrade(case, old, current):
    """Prose is intentionally rewritten; check every machine-enforced role setting."""
    expected = {key: value for key, value in old.items() if key not in ('description', 'developer_instructions')}
    expected['name'] = current_name(old['name'])
    if expected['name'] == 'astra_ultra_specialist':
        expected.update(model='gpt-6.3-astra', model_reasoning_effort='ultra')
    else:
        expected.update(model='gpt-6.3-astra', model_reasoning_effort='xhigh')
    actual = dict(current)
    case.assertTrue(actual.pop('description').strip())
    instructions = actual.pop('developer_instructions')
    case.assertTrue(instructions.strip())
    case.assertNotEqual(instructions, old['developer_instructions'])
    case.assertEqual(actual, expected)


def expected_config_bytes(old):
    """Apply just the known fixture assignments and preserve all surrounding bytes."""
    return (old.replace(b'model = "gpt-6.2-astra"', b'model = "gpt-6.3-astra"', 1)
               .replace(b'default_subagent_model = "gpt-6.2-sol"', b'default_subagent_model = "gpt-6.3-astra"', 1)
               .replace(b'model = "gpt-6-astra"', b'model = "gpt-6.3-astra"', 1)
               .replace(b'default_subagent_model = "gpt-6.1-sol"', b'default_subagent_model = "gpt-6.3-astra"', 1)
               .replace(b'default_subagent_reasoning_effort = "max"', b'default_subagent_reasoning_effort = "xhigh"', 1))
