%% SPDX-License-Identifier: Apache-2.0
%% Bounded shared ETS, ownership transfer and process-local cleanup workload.
-module(ets_service).
-behaviour(application).
-behaviour(gen_server).
-export([start/2,stop/1,init/1,handle_call/3,handle_cast/2,handle_info/2,reference/0]).

start(normal,[]) -> gen_server:start_link({local,?MODULE},?MODULE,[],[]).
stop(_) -> ok.

init([]) ->
    Schedulers = erlang:system_info(schedulers_online),
    true = Schedulers =:= 1 orelse Schedulers =:= 2,
    Deadline = erlang:monotonic_time(millisecond)+5000,
    Shared = ets:new(shared,[set,public,{write_concurrency,true},{read_concurrency,true}]),
    true = ets:insert(Shared,{total,0}),
    Parent = self(),
    Workers = [{Lane,spawn_opt(fun() -> writer(Parent,Shared,Lane,Schedulers,Deadline) end,
                              [monitor,{scheduler,min(Lane,Schedulers)}])}
               || Lane <- [1,2]],
    Private = [receive {writer_ready,Pid,Lane,Table} ->
        Pid = ets:info(Table,owner),
        badarg(fun() -> ets:lookup(Table,scratch) end),
        {Lane,Pid,Ref,Table}
    after remaining(Deadline) -> error(writer_ready_timeout)
    end || {Lane,{Pid,Ref}} <- Workers],
    lists:foreach(fun({_,Pid,_,_}) -> Pid ! start end,Private),
    lists:foreach(fun({Lane,Pid,Ref,Table}) ->
        receive {writer_done,Pid,Lane,1000,500500,10} -> ok
        after remaining(Deadline) -> error(writer_done_timeout) end,
        down(Pid,Ref,Deadline),
        undefined = ets:info(Table),
        local_cleanup(Pid,case Lane of 1 -> writer1; 2 -> writer2 end)
    end,Private),
    [{total,1001000}] = ets:lookup(Shared,total),
    2001 = ets:info(Shared,size),
    2000 = ets:select_count(Shared,[{{{'$1','$2'},'_'},[],[true]}]),
    lists:foreach(fun(Lane) ->
        lists:foreach(fun(N) ->
            Expected = payload(Lane,N),
            [{{Lane,N},Expected}] = ets:lookup(Shared,{Lane,N})
        end,lists:seq(1,1000))
    end,[1,2]),
    Heir = inherit(Deadline),
    PrivateRoundtrip = giveaway(Deadline),
    true = erlang:monotonic_time(millisecond) =< Deadline,
    io:format("ets_service ready schedulers=~B rows=2000 total=1001000 gc=20 transfers=3 exits=4~n",
              [Schedulers]),
    {ok,#{shared=>Shared,heir=>Heir,private=>PrivateRoundtrip}}.

writer(Parent,Shared,Lane,Schedulers,Deadline) ->
    Scheduler = min(Lane,Schedulers),
    Scheduler = erlang:system_info(scheduler_id),
    Scratch = ets:new(scratch,[set,private]),
    true = ets:insert(Scratch,{scratch,binary:copy(<<Lane>>,16384)}),
    Parent ! {writer_ready,self(),Lane,Scratch},
    receive start -> ok after remaining(Deadline) -> error(writer_start_timeout) end,
    {1000,500500,10} = lists:foldl(fun(N,{Count,Sum,Collections}) ->
        true = ets:insert(Shared,{{Lane,N},payload(Lane,N)}),
        _ = ets:update_counter(Shared,total,{2,N}),
        Collect = case N rem 100 of
            0 -> true = erlang:garbage_collect(), 1;
            _ -> 0
        end,
        {Count+1,Sum+N,Collections+Collect}
    end,{0,0,0},lists:seq(1,1000)),
    Scheduler = erlang:system_info(scheduler_id),
    mark_normal(Scheduler,Schedulers),
    Parent ! {writer_done,self(),Lane,1000,500500,10}.

payload(Lane,N) -> binary:copy(<<Lane:32,N:32>>,16).

inherit(Deadline) ->
    Parent = self(),
    {Owner,Ref} = spawn_monitor(fun() ->
        Table = ets:new(inherited,[set,{heir,Parent,{native_heir,1}}]),
        true = ets:insert(Table,{retained,<<"heir data">>}),
        Parent ! {heir_ready,self(),Table},
        receive release -> ok after remaining(Deadline) -> error(heir_release_timeout) end
    end),
    Table = receive {heir_ready,Owner,T} -> T
    after remaining(Deadline) -> error(heir_ready_timeout) end,
    Owner = ets:info(Table,owner),
    badarg(fun() -> ets:insert(Table,{forbidden,true}) end),
    Owner ! release,
    receive {'ETS-TRANSFER',Table,Owner,{native_heir,1}} -> ok
    after remaining(Deadline) -> error(heir_transfer_timeout) end,
    down(Owner,Ref,Deadline),
    Parent = ets:info(Table,owner),
    [{retained,<<"heir data">>}] = ets:lookup(Table,retained),
    true = ets:insert(Table,{restored,true}),
    local_cleanup(Owner,heir_owner),
    Table.

giveaway(Deadline) ->
    Parent = self(),
    Table = ets:new(roundtrip,[set,private]),
    true = ets:insert(Table,{retained,<<"giveaway data">>}),
    {Recipient,Ref} = spawn_monitor(fun() ->
        receive {'ETS-TRANSFER',Table,Parent,{giveaway,2}} -> ok
        after remaining(Deadline) -> error(giveaway_transfer_timeout) end,
        [{retained,<<"giveaway data">>}] = ets:lookup(Table,retained),
        Parent ! {recipient_ready,self()},
        receive release -> ok after remaining(Deadline) -> error(giveaway_release_timeout) end,
        true = ets:give_away(Table,Parent,{returned,2})
    end),
    true = ets:give_away(Table,Recipient,{giveaway,2}),
    receive {recipient_ready,Recipient} -> ok
    after remaining(Deadline) -> error(recipient_ready_timeout) end,
    Recipient = ets:info(Table,owner),
    badarg(fun() -> ets:lookup(Table,retained) end),
    badarg(fun() -> ets:insert(Table,{forbidden,true}) end),
    Recipient ! release,
    receive {'ETS-TRANSFER',Table,Recipient,{returned,2}} -> ok
    after remaining(Deadline) -> error(giveaway_return_timeout) end,
    down(Recipient,Ref,Deadline),
    Parent = ets:info(Table,owner),
    [{retained,<<"giveaway data">>}] = ets:lookup(Table,retained),
    local_cleanup(Recipient,giveaway_owner),
    Table.

remaining(Deadline) -> max(0,Deadline-erlang:monotonic_time(millisecond)).

down(Pid,Ref,Deadline) ->
    receive {'DOWN',Ref,process,Pid,normal} -> ok
    after remaining(Deadline) -> error({process_down_timeout,Pid}) end.

badarg(Fun) ->
    try Fun(),error(expected_badarg)
    catch error:badarg -> ok end.

local_cleanup(Pid,Role) -> erlang:display({ets_service_cleanup,Role,Pid}).

-ifdef(KNYTOS_ERTS_NATIVE).
mark_normal(Scheduler,2) -> Scheduler = erlang:system_info(knytos_scheduler_marker);
mark_normal(_,1) -> ok.
-else.
mark_normal(_,_) -> ok.
-endif.

handle_call(get,_,State) -> {reply,State,State}.
handle_cast(_,State) -> {noreply,State}.
handle_info(_,State) -> {noreply,State}.

%% Stock OTP reference: the same body, with native LP markers compiled out.
reference() ->
    try
        {ok,Pid} = gen_server:start(?MODULE,[],[]),
        Tables = gen_server:call(Pid,get),
        ok = gen_server:stop(Pid),
        maps:foreach(fun(_,Table) -> undefined = ets:info(Table) end,Tables),
        erlang:display({ets_host_reference,pass}),
        halt(0)
    catch Class:Reason:Stack ->
        erlang:display({ets_host_reference,Class,Reason,Stack}),
        halt(2)
    end.
