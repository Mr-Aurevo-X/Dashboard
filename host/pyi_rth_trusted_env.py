# Copyright (C) 2026 Mr-Aurevo-X
# SPDX-License-Identifier: GPL-3.0-or-later
# Author: Mr-Aurevo-X · https://github.com/Mr-Aurevo-X

"""PyInstaller runtime hook: clean the environment before the hook of setuptools, which loads OpenSSL."""
import trusted_env

trusted_env.apply()
