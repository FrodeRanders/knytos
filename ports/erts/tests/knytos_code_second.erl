%% SPDX-License-Identifier: Apache-2.0
-module(knytos_code_second).
-export([value/1]).

value(N) when is_integer(N) -> {from_binary, N, N + 7}.
