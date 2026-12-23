%% SPDX-License-Identifier: Apache-2.0
-module(stop_service).
-behaviour(application).
-behaviour(supervisor).
-export([start/2, prep_stop/1, stop/1, init/1, start_child/0]).

start(normal, []) ->
    {ok, Sup} = supervisor:start_link(?MODULE, []),
    {ok, Sup, Sup}.

init([]) ->
    {ok, {{one_for_one, 1, 5},
          [{child, {?MODULE, start_child, []}, permanent, 1000, worker, [?MODULE]}]}}.

start_child() ->
    Parent = self(),
    Child = spawn_link(fun() ->
        process_flag(trap_exit, true),
        Parent ! {started, self()},
        receive
            {'EXIT', Parent, shutdown} ->
                erlang:display({stop_service,child_shutdown}),
                exit(shutdown)
        end
    end),
    receive {started, Child} -> {ok, Child} end.

-ifdef(OVERLAP_STOP).
%% Keep the callback live for a bounded interval. Only the authenticated
%% request observed by startup establishes that the two drains overlapped.
-define(PREPARE, receive after 2000 -> erlang:display({stop_service,resuming}) end).
-else.
-define(PREPARE, ok).
-endif.

prep_stop(Sup) ->
    true = is_process_alive(Sup),
    erlang:display({stop_service,prep_stop}),
    ?PREPARE,
    Sup.

stop(Sup) ->
    false = is_process_alive(Sup),
    [] = erlang:ports(),
    erlang:display({stop_service,stop}),
    ok.
