%% SPDX-License-Identifier: Apache-2.0
-module(stalled_stop_service).
-behaviour(application).
-behaviour(supervisor).
-export([start/2, prep_stop/1, stop/1, init/1]).

start(normal, []) ->
    {ok, Sup} = supervisor:start_link(?MODULE, []),
    {ok, Sup, Sup}.

init([]) ->
    {ok, {{one_for_one, 0, 5}, []}}.

prep_stop(Sup) ->
    true = is_process_alive(Sup),
    erlang:display({stalled_stop_service,prep_stop}),
    %% Only the signed deployment grace bounds this deliberately stalled callback.
    receive after infinity -> Sup end.

stop(_) ->
    erlang:display({stalled_stop_service,unexpected_stop}).
