%% SPDX-License-Identifier: Apache-2.0
-module(knytos_io_probe).
-export([run/0, producer/2]).

run() ->
    try probe()
    catch Class:Reason:Stack ->
        erlang:display({beam_io_failure,Class,Reason,Stack}),
        erlang:halt(abort)
    end.

probe() ->
    process_flag(trap_exit,true),
    Tid = logger_config:new(logger),
    true = logger_config:create(Tid,primary,
        #{level => none, metadata => #{}, filters => [],
          filter_default => log, handlers => []}),
    {ok,OutBridge} = standard_error:start_native_link(stdout),
    {ok,ErrBridge} = standard_error:start_native_link(stderr),
    Out = whereis(user),
    Err = whereis(standard_error),
    true = is_pid(Out),
    true = is_pid(Err),
    false = Out =:= Err,
    Previous = group_leader(),
    true = group_leader(Out,self()),
    erlang:display({beam_io_phase,services_started}),
    Opts = io:getopts(Out),
    {encoding,unicode} = lists:keyfind(encoding,1,Opts),
    {terminal,false} = lists:keyfind(terminal,1,Opts),
    ok = io:setopts(Err,[{encoding,latin1}]),
    {error,enotsup} = io:setopts(Out,[{encoding,bogus}]),
    {error,enotsup} = io:setopts(Out,[{encoding,latin1},{onlcr,true}]),
    {terminal,false} = lists:keyfind(terminal,1,io:getopts(Out)),
    {encoding,unicode} = lists:keyfind(encoding,1,io:getopts(Out)),
    {encoding,latin1} = lists:keyfind(encoding,1,io:getopts(Err)),
    {error,enotsup} = io:request(Out,{get_line,unicode,[]}),
    {error,enotsup} = io:request(Err,{get_chars,unicode,[],1}),
    {error,enotsup} = io:columns(Out),
    {error,enotsup} = io:rows(Err),
    {error,put_chars} = io:request(Out,{put_chars,unicode,<<255>>}),
    {error,emsgsize} = io:request(Out,{put_chars,unicode,binary:copy(<<$x>>,4097)}),
    ok = io:put_chars(Out,["beam_io_unicode ",16#3bb,10]),
    ok = io:put_chars(Err,["beam_io_latin1 ",16#e9,10]),
    ok = io:put_chars(Out,"beam_io_controls\tX\rY\\Z\n"),
    ok = io:put_chars(Out,binary:copy(<<$L>>,300)),
    ok = io:put_chars(Out,[]),
    %% All producer processes inherit the real standard_io group leader.
    Parent = self(),
    lists:foreach(fun(N) ->
        {Pid,Ref} = spawn_monitor(?MODULE,producer,[Parent,N]),
        receive {io_producer_done,Pid,N,Out} -> ok
        after 2000 -> error({io_producer_timeout,N}) end,
        receive {'DOWN',Ref,process,Pid,normal} -> ok
        after 2000 -> error({io_producer_down_timeout,N}) end
    end,lists:seq(1,4)),
    erlang:display({beam_io_phase,routing_pass}),
    true = group_leader(Previous,self()),
    OutRef = monitor(process,Out),
    ErrRef = monitor(process,Err),
    OBRef = monitor(process,OutBridge),
    EBRef = monitor(process,ErrBridge),
    ok = gen_server:stop(OutBridge,normal,2000),
    ok = gen_server:stop(ErrBridge,normal,2000),
    down(OutRef,killed), down(ErrRef,killed),
    down(OBRef,normal), down(EBRef,normal),
    undefined = whereis(user),
    undefined = whereis(standard_error),
    undefined = whereis(knytos_stdout_sup),
    undefined = whereis(standard_error_sup),
    erlang:display({beam_io_phase,services_stopped}),
    erlang:display({knytos_beam_io,40,40,logs_pass}),
    erlang:halt(abort).

producer(Parent,N) ->
    lists:foreach(fun(I) ->
        ok = io:format("beam_io_stdout ~B ~B~n",[N,I]),
        ok = io:format(standard_error,"beam_io_stderr ~B ~B~n",[N,I])
    end,lists:seq(1,10)),
    Parent ! {io_producer_done,self(),N,group_leader()}.

down(Ref,Reason) ->
    receive {'DOWN',Ref,process,_Pid,Reason} -> ok
    after 2000 -> error({io_service_down_timeout,Reason}) end.
