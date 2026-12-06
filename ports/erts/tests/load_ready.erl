%% SPDX-License-Identifier: Apache-2.0
-module(load_ready).
-on_load(initialize/0).
-export([value/0]).

initialize() -> load_service:callback(?MODULE,ok).
value() -> {initialized,42}.
