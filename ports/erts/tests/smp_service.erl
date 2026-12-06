%% SPDX-License-Identifier: Apache-2.0
%% Real processes bound to distinct normal schedulers and native LPs.
-module(smp_service).
-behaviour(application).
-behaviour(gen_server).
-export([start/2,stop/1,init/1,handle_call/3,handle_cast/2,handle_info/2]).

start(normal,[]) -> gen_server:start_link({local,?MODULE},?MODULE,[],[]).
stop(_) -> ok.

init([]) ->
    2 = erlang:system_info(schedulers),
    2 = erlang:system_info(schedulers_online),
    Parent = self(),
    Deadline = erlang:monotonic_time(millisecond)+2000,
    First = spawn_opt(fun() -> first(Parent,Deadline) end,[link,{scheduler,1}]),
    Second = spawn_opt(fun() -> second(Parent,Deadline,0,0) end,[link,{scheduler,2}]),
    First ! {peer,Second},
    receive {lane_done,First,1,1000,500500} -> ok
    after max(0,Deadline-erlang:monotonic_time(millisecond)) -> error(first_timeout) end,
    receive {lane_done,Second,2,1000,500500} -> ok
    after max(0,Deadline-erlang:monotonic_time(millisecond)) -> error(second_timeout) end,
    io:format("smp_service ready schedulers=2 messages=2000 checksum=1001000~n"),
    {ok,{First,Second}}.

first(Parent,Deadline) ->
    1 = erlang:system_info(scheduler_id),
    Peer = receive {peer,Pid} -> Pid
    after max(0,Deadline-erlang:monotonic_time(millisecond)) -> error(peer_timeout) end,
    {1000,500500} = lists:foldl(fun(I,{Count,Sum}) ->
        Payload = binary:copy(<<(I rem 256)>>,260),
        Peer ! {packet,self(),#{sequence=>I,payload=>Payload}},
        receive {reply,Peer,I,Payload} -> {Count+1,Sum+I}
        after max(0,Deadline-erlang:monotonic_time(millisecond)) -> error(reply_timeout) end
    end,{0,0},lists:seq(1,1000)),
    Peer ! finish,
    done(Parent,1,1000,500500).

second(Parent,Deadline,Count,Sum) ->
    2 = erlang:system_info(scheduler_id),
    receive
        {packet,Peer,#{sequence:=I,payload:=Payload}} ->
            true = I =:= Count+1,
            Payload = binary:copy(<<(I rem 256)>>,260),
            Peer ! {reply,self(),I,Payload},
            second(Parent,Deadline,Count+1,Sum+I);
        finish ->
            1000 = Count, 500500 = Sum,
            done(Parent,2,Count,Sum)
    after max(0,Deadline-erlang:monotonic_time(millisecond)) -> error(packet_timeout)
    end.

done(Parent,Lane,Count,Sum) ->
    true = erlang:garbage_collect(),
    Lane = erlang:system_info(scheduler_id),
    Lane = erlang:system_info(knytos_scheduler_marker),
    Text = io_lib:format("lane=~B scheduler=~B messages=~B checksum=~B",[Lane,Lane,Count,Sum]),
    %% This record carries lane results. display_string executes dirty; the
    %% preceding normal-scheduler marker supplies the LP placement observation.
    ok = knytos_erts_io:log(3,<<"erts.smp">>,unicode:characters_to_binary(Text)),
    Parent ! {lane_done,self(),Lane,Count,Sum},
    receive stop -> ok end.

handle_call(get,_,State) -> {reply,ok,State}.
handle_cast(_,State) -> {noreply,State}.
handle_info(_,State) -> {noreply,State}.
