%% SPDX-License-Identifier: Apache-2.0
-module(knytos_code_payload).
-export([value/1]).

value(N) when is_integer(N) -> {from_code_path, N, N * N}.
