%% SPDX-License-Identifier: Apache-2.0
-module(report_service).
-behaviour(application).
-behaviour(gen_server).
-export([start/2,stop/1,init/1,handle_call/3,handle_cast/2,handle_info/2,fail/0]).

start(normal,[]) -> gen_server:start_link(?MODULE,[],[]).
stop(_) -> ok.

-ifdef(REPORT_START_FAILURE).
init([]) -> error(report_probe_start_failure).
-else.
init([]) ->
    {ok,#{module := knytos_erts_logger}=Before} = logger:get_handler_config(default),
    {Pid,Ref} = proc_lib:spawn_opt(?MODULE,fail,[],[monitor]),
    receive
        {'DOWN',Ref,process,Pid,{report_probe_failure,[{?MODULE,fail,0,_}|_]}} ->
            erlang:display({report_probe_down,Pid})
    after 2000 -> error(report_probe_timeout)
    end,
    {ok,Before} = logger:get_handler_config(default),
    ok = logger:warning("report_probe handler retained"),
    ok = io:put_chars("report_service ready\n"),
    {ok,[]}.
-endif.

fail() -> error(report_probe_failure).

handle_call(get,_,State) -> {reply,ok,State}.
handle_cast(_,State) -> {noreply,State}.
handle_info(_,State) -> {noreply,State}.
