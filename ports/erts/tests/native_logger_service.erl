%% SPDX-License-Identifier: Apache-2.0
%% Packaged service qualification of the real OTP/native logger boundary.
-module(native_logger_service).
-behaviour(application).
-behaviour(gen_server).
-export([start/2,stop/1,init/1,handle_call/3,handle_cast/2,handle_info/2]).

start(normal,[]) ->
    ok = logger:set_primary_config(level,debug),
    ok = logger:set_handler_config(default,level,debug),
    %% OTP's default domain filter excludes custom domains. Select an explicit
    %% aggregate alongside the two filtered diagnostic namespaces below.
    ok = logger:set_handler_config(default,filters,[]),
    ok = logger:set_handler_config(default,filter_default,log),
    ok = add(audit,<<"demo.audit">>,audit),
    ok = add(worker,<<"demo.worker">>,worker),
    Parent = self(),
    Deadline = erlang:monotonic_time(millisecond)+2000,
    Producers = [spawn_monitor(fun() ->
        Domain = case N rem 2 of 1 -> audit; 0 -> worker end,
        Levels = [emergency,alert,critical,error,warning,notice,info,debug],
        lists:foreach(fun({Level,I}) ->
            ok = logger:log(Level,"native_logger producer=~B item=~B",[N,I],
                            #{domain=>[Domain]})
        end,lists:zip(Levels,lists:seq(1,8))),
        Parent ! {producer_done,self()}
    end) || N <- lists:seq(1,4)],
    lists:foreach(fun({Pid,Ref}) ->
        receive {producer_done,Pid} -> ok
        after max(0,Deadline-erlang:monotonic_time(millisecond)) -> error(producer_timeout) end,
        receive {'DOWN',Ref,process,Pid,normal} -> ok
        after max(0,Deadline-erlang:monotonic_time(millisecond)) -> error(producer_down_timeout) end
    end,Producers),
    ok = logger:update_handler_config(audit,config,#{log_id=><<"demo.audit.v2">>}),
    ok = logger:notice("native_logger changed",#{domain=>[audit]}),
    {error,_} = logger:update_handler_config(audit,config,#{log_id=><<"bad]id">>}),
    {ok,#{config:=#{log_id:=<<"demo.audit.v2">>}}} = logger:get_handler_config(audit),
    {error,_} = logger:update_handler_config(audit,config,#{unsupported=>true}),
    {error,_} = logger:set_handler_config(audit,formatter,{logger_formatter,#{}}),
    ok = logger:warning("native_logger preserved",#{domain=>[audit]}),
    ok = logger:remove_handler(audit),
    ok = logger:remove_handler(worker),
    ok = logger:error("native_logger removed",#{domain=>[audit]}),
    controls(),
    ok = logger:set_primary_config(level,warning),
    {ok,Pid} = gen_server:start_link({local,?MODULE},?MODULE,[],[]),
    io:format("native_logger ready records=69 producers=4~n"),
    {ok,Pid}.

add(Name,Id,Domain) ->
    logger:add_handler(Name,knytos_erts_logger,
        #{level=>debug,config=>#{log_id=>Id},filter_default=>stop,
          filters=>[{domain,{fun logger_filters:domain/2,{log,equal,[Domain]}}}]}).

controls() ->
    lists:foreach(fun(Id) ->
        false = knytos_erts_io:valid_log_id(Id),
        {error,einval} = knytos_erts_io:log(3,Id,<<"native_logger_rejected">>)
    end,[<<>>,<<"bad]">>,<<"../path">>,<<"a b">>,<<255>>,binary:copy(<<$x>>,49),atom_id]),
    lists:foreach(fun(Level) ->
        {error,einval} = knytos_erts_io:log(Level,<<"valid">>,<<"native_logger_rejected">>)
    end,[0,7,debug]),
    {error,eilseq} = knytos_erts_io:log(3,<<"valid">>,<<"native_logger_rejected",255>>),
    {error,emsgsize} = knytos_erts_io:log(3,<<"valid">>,binary:copy(<<$x>>,4097)),
    lists:foreach(fun(Route) ->
        badarg(fun() -> erlang:display_string(Route,<<"native_logger_rejected">>) end)
    end,[{knytos_log,0,<<"valid">>},{knytos_log,7,<<"valid">>},
         {knytos_log,3,<<>>},{knytos_log,3,binary:copy(<<$x>>,49)},
         {knytos_log,3,<<"bad]">>},{knytos_log,3,<<"a b">>},
         {knytos_log,3,<<"../path">>},{knytos_log,3,<<255>>},
         {knytos_log,3,"list_id"},{knytos_log,3,<<1:1>>},
         {knytos_log,3},{knytos_log,3,<<"valid">>,extra},{other,3,<<"valid">>}]),
    lists:foreach(fun(Body) ->
        badarg(fun() -> erlang:display_string({knytos_log,3,<<"valid">>},Body) end)
    end,[<<"native_logger_rejected\n">>,<<"native_logger_rejected\r">>,
         <<255>>,<<0>>,<<16#2028/utf8>>,<<1:1>>,not_text,binary:copy(<<$x>>,129)]),
    MaxId = binary:copy(<<$m>>,48),
    true = erlang:display_string({knytos_log,1,MaxId},<<"native_logger max_id">>),
    true = erlang:display_string({knytos_log,6,<<"z">>},"native_logger min_id"),
    Bytes = <<"demo.unaligned">>,
    Bits = <<0:1,Bytes/binary,0:7>>,
    Size = byte_size(Bytes),
    <<_:1,Unaligned:Size/binary,_:7>> = Bits,
    true = erlang:display_string({knytos_log,2,Unaligned},<<"native_logger unaligned">>),
    true = erlang:display_string({knytos_log,3,<<"demo.empty">>},<<>>),
    ok = knytos_erts_io:log(4,<<"demo.controls">>,<<"native_logger controls\tA\rB\\C\n">>),
    ok = knytos_erts_io:log(1,<<"demo.frames">>,binary:copy(<<16#3bb/utf8>>,70)),
    ok = knytos_erts_io:log(3,<<"demo.empty.helper">>,<<>>),
    ok = io:put_chars("native_logger stdout\n"),
    ok = io:put_chars(standard_error,"native_logger stderr\n").

badarg(Fun) ->
    try Fun(),error(accepted_invalid_log)
    catch error:badarg -> ok end.

stop(_) -> ok.
init([]) -> {ok,[] }.
handle_call(get,_,State) -> {reply,ok,State}.
handle_cast(_,State) -> {noreply,State}.
handle_info(_,State) -> {noreply,State}.
