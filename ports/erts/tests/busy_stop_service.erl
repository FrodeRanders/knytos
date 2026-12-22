%% SPDX-License-Identifier: Apache-2.0
-module(busy_stop_service).
-behaviour(application).
-behaviour(supervisor).
-export([start/2, prep_stop/1, stop/1, init/1, start_child/1]).

start(normal, []) ->
    2 = erlang:system_info(schedulers_online),
    {ok, Sup} = supervisor:start_link(?MODULE, []),
    {ok, Sup, Sup}.

init([]) ->
    Children = [{Lane, {?MODULE, start_child, [Lane]}, permanent, 1000, worker, [?MODULE]}
                || Lane <- [1,2]],
    {ok, {{one_for_one, 0, 5}, Children}}.

start_child(Lane) ->
    Parent = self(),
    Child = spawn_opt(fun() ->
        process_flag(trap_exit, true),
        Lane = erlang:system_info(scheduler_id),
        self() ! {batch,1},
        work(Parent,Lane,0,0)
    end, [link,{scheduler,Lane}]),
    receive {started,Child} -> {ok,Child} end.

%% Each lane admits exactly one numbered batch at a time. Even when a
%% drain arrives mid-computation, finish the queued batch before replying.
work(Parent,Lane,Count,Sum) ->
    receive
        {batch,N} when N =:= Count+1 ->
            Next = batch(256,Lane,Sum),
            self() ! {batch,N+1},
            case N of
                16 ->
                    erlang:display({busy_started,Lane,self(),N}),
                    Parent ! {started,self()};
                _ -> ok
            end,
            work(Parent,Lane,N,Next);
        {drain,From,Ref} ->
            Lane = erlang:system_info(scheduler_id),
            receive
                {batch,N} when N =:= Count+1 ->
                    Final = batch(256,Lane,Sum),
                    From ! {drained,Ref,self(),Lane,Count,N,Final}
            end,
            receive
                {'EXIT',Parent,shutdown} ->
                    erlang:display({busy_shutdown,Lane,self()}),
                    exit(shutdown)
            end
    end.

batch(0,_,Sum) -> Sum;
batch(I,Lane,Sum) -> batch(I-1,Lane,Sum+I*Lane).

prep_stop(Sup) ->
    Children = supervisor:which_children(Sup),
    2 = length(Children),
    erlang:display({stop_service,prep_stop}),
    Ref = make_ref(),
    [Pid ! {drain,self(),Ref} || {_,Pid,_,_} <- Children],
    lists:foreach(fun(Lane) ->
        {Lane,Pid,worker,_} = lists:keyfind(Lane,1,Children),
        receive
            {drained,Ref,Pid,Lane,Count,N,Sum} ->
                true = Count >= 16 andalso N =:= Count+1 andalso Sum =:= N*32896*Lane,
                erlang:display({busy_drained,Lane,Pid,Count,N,Sum})
        end
    end,[1,2]),
    Sup.

stop(Sup) ->
    false = is_process_alive(Sup),
    [] = erlang:ports(),
    erlang:display({stop_service,stop}),
    ok.
