%% SPDX-License-Identifier: Apache-2.0
-module(load_reject).
-on_load(initialize/0).
-export([value/0]).

initialize() -> load_service:callback(?MODULE,rejected).
value() -> error(rejected_code_was_published).
