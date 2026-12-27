# SPDX-License-Identifier: BSD-3-Clause
# Copyright (C) 2026-present Team CoreELEC (https://coreelec.org)
"""Cobalt identifies as a Samsung TV by default: a Fire TV only gets protected streams."""


def test_samsung_user_agent_by_default(start_env):
  agent = start_env({})['TIZENTUBE_USER_AGENT']
  assert agent.startswith('Mozilla/5.0 (SMART-TV; LINUX; Tizen ')
