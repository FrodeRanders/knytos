%% SPDX-License-Identifier: Apache-2.0
-module(partial_stop_service).
-behaviour(application).
-export([start/2, stop/1]).

start(normal, []) ->
    Init = whereis(init),
    true = is_pid(Init),
    erlang:display({partial_stop_service,starting,Init,self()}),
    %% Deliberately keep the application master inside start/2. The original
    %% native boot watchdog bounds this phase if replacement never arrives.
    receive after infinity -> {error,unexpected_return} end.

stop(_) ->
    erlang:display({partial_stop_service,unexpected_stop}).
