%% SPDX-License-Identifier: Apache-2.0
%% Actual upstream static NIFs, with private resources per managed worker.
-module(builtin_service).
-behaviour(application).
-behaviour(gen_server).
-export([start/2,stop/1,init/1,handle_call/3,handle_cast/2,handle_info/2,reference/0]).

start(normal,[]) -> gen_server:start_link({local,?MODULE},?MODULE,[],[]).
stop(_) -> ok.

init([]) ->
    Deadline = erlang:monotonic_time(millisecond)+5000,
    Schedulers = erlang:system_info(schedulers_online),
    true = Schedulers =:= 1 orelse Schedulers =:= 2,
    %% Unsupported dynamic loading must return an error without changing the
    %% already initialized static providers or killing the caller.
    {error,{load_failed,_}} = erlang:load_nif("/knytos-no-external-nif",0),
    lists:foreach(fun(First) -> batch(First,Schedulers,Deadline) end,
                  [1,5,9,13,17,21,25,29]),
    true = erlang:monotonic_time(millisecond) =< Deadline,
    io:format("builtin_service ready workers=32 bytes=524288 zip=32 buffers=32 schedulers=~B~n",
              [Schedulers]),
    {ok,#{}}.

batch(First,Schedulers,Deadline) ->
    Parent = self(),
    Workers = [{N,spawn_opt(fun() ->
        Lane = 1+(N rem Schedulers),
        Lane = erlang:system_info(scheduler_id),
        mark_normal(Lane,N,Schedulers),
        Sum = exercise(N),
        true = erlang:garbage_collect(),
        Parent ! {builtin_done,self(),N,Sum}
    end,[monitor,{scheduler,1+(N rem Schedulers)}])} || N <- lists:seq(First,First+3)],
    lists:foreach(fun({N,{Pid,Ref}}) ->
        Expected = 128*lists:sum([((N+I) rem 256) || I <- lists:seq(1,128)]),
        receive
            {builtin_done,Pid,N,Actual} -> Expected = Actual;
            {'DOWN',Ref,process,Pid,Reason} -> error({builtin_failed,N,Reason})
        after remaining(Deadline) -> error(builtin_result_timeout) end,
        receive {'DOWN',Ref,process,Pid,normal} -> ok
        after remaining(Deadline) -> error(builtin_exit_timeout) end,
        erlang:display({builtin_cleanup,N,Pid})
    end,Workers).

exercise(N) ->
    Chunks = [binary:copy(<<((N+I) rem 256)>>,128) || I <- lists:seq(1,128)],
    Input = iolist_to_binary(Chunks),
    Buffer = prim_buffer:new(),
    acquired = prim_buffer:try_lock(Buffer),
    busy = prim_buffer:try_lock(Buffer),
    ok = prim_buffer:unlock(Buffer),
    ok = prim_buffer:write(Buffer,Chunks),
    16384 = prim_buffer:size(Buffer),
    {ok,0} = prim_buffer:find_byte_index(Buffer,(N+1) rem 256),
    badarg(fun() -> prim_buffer:read(Buffer,-1) end),
    16384 = prim_buffer:size(Buffer),
    Prefix = prim_buffer:read(Buffer,32),
    Rest = prim_buffer:read_iovec(Buffer,16352),
    Input = iolist_to_binary([Prefix|Rest]),
    0 = prim_buffer:size(Buffer),
    ok = prim_buffer:write(Buffer,[Input]),
    ok = prim_buffer:wipe(Buffer),
    0 = prim_buffer:size(Buffer),
    Compressed = zlib:compress(Input),
    Input = zlib:uncompress(Compressed),
    badarg(fun() -> prim_buffer:size(not_a_buffer) end),
    lists:sum(binary_to_list(Input)).

badarg(Fun) ->
    try Fun(),error(expected_badarg)
    catch error:badarg -> ok end.
remaining(Deadline) -> max(0,Deadline-erlang:monotonic_time(millisecond)).

-ifdef(KNYTOS_ERTS_NATIVE).
mark_normal(Lane,N,2) when N =< 2 -> Lane = erlang:system_info(knytos_scheduler_marker);
mark_normal(_,_,_) -> ok.
-else.
mark_normal(_,_,_) -> ok.
-endif.

handle_call(get,_,State) -> {reply,State,State}.
handle_cast(_,State) -> {noreply,State}.
handle_info(_,State) -> {noreply,State}.

reference() ->
    try
        {ok,Pid} = gen_server:start(?MODULE,[],[]),
        ok = gen_server:stop(Pid),
        erlang:display({builtin_host_reference,pass}),halt(0)
    catch Class:Reason:Stack ->
        erlang:display({builtin_host_reference,Class,Reason,Stack}),halt(2)
    end.
